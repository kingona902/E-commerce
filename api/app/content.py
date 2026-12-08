import hashlib
import json
import re
from .db import uid, now
from .errors import require, entity, expected
from .demo import product_facts
from .adapter import generate

RULE_VERSION='v2.0'

def current_product(store):
    return max(store.rows('product'),key=lambda p:p['version'])

def update_product(store,payload):
    p=current_product(store)
    expected(p,payload['expected_version'])
    new={k:v for k,v in payload.items() if k!='expected_version'}
    new.update(id=uid('product'),version=p['version']+1)
    new['facts']=product_facts(new)
    return store.put('product',new)

def latest(store, key):
    all_content=store.rows('content')
    match=next((x for x in all_content if x['id']==key),None)
    cid=match['content_id'] if match else key
    versions=[x for x in all_content if x['content_id']==cid]
    require(bool(versions),'内容不存在','NOT_FOUND',404)
    return max(versions,key=lambda x:x['version'])

def decorated(store,item):
    result=dict(item)
    reviews=[r for r in store.rows('review') if r['content_version_id']==item['id']]
    result['review']=reviews[-1] if reviews else None
    result['status']='APPROVED' if result['review'] and result['review']['approved'] else 'BLOCKED' if result['review'] and result['review']['verdict']=='BLOCK' else 'REVIEW_PENDING'
    if item['product_version_id']!=current_product(store)['id']:
        result['status']='STALE'
        result['stale_reason']='资料已更新；历史批准保留但不再可发布'
    return result

def render(blocks,p):
    facts={f['fact_id']:f['display'] for f in p['facts']}
    labels={'name':'产品','specification':'规格','moq':'起订量','quote_policy':'报价','usage':'用途'}
    return '\n\n'.join((labels.get(b.get('fact_id'),'事实')+'：'+facts.get(b.get('fact_id'),'[未知事实]')) if b['type']=='fact_ref' else b.get('text','') for b in blocks)

def check_content(store,c):
    p=entity(store,'product',c['product_version_id'])
    findings=[]
    verdict='PASS'
    facts={f['fact_id'] for f in p['facts']}
    if p['id']!=current_product(store)['id']:
        findings.append('资料版本已过期');verdict='BLOCK'
    if any(b['type']=='fact_ref' and b.get('fact_id') not in facts for b in c['blocks']):
        findings.append('未知事实引用');verdict='BLOCK'
    text=c['rendered_text']
    if re.search(r'100\s*%|百分之百|保证治|永久|绝对安全|全网第一|包治|零风险',text):
        findings.append('命中已配置阻断表述');verdict='BLOCK'
    # User/model prose never gets promoted into trusted fact slots.
    free=' '.join(b.get('text','') for b in c['blocks'] if b['type']!='fact_ref')
    if re.search(r'\d+\s*(元|毫升|mL|瓶|%|分钟)|无毒|无害|见效|杀菌|认证|治愈',free,re.I) or any(b['type']=='review_text' for b in c['blocks']):
        findings.append('自由声明需要人工核实；数字、单位或功效不由事实引用证明')
        if verdict!='BLOCK':verdict='REVIEW'
    digest=hashlib.sha256(json.dumps(c['blocks'],ensure_ascii=False,sort_keys=True).encode()).hexdigest()
    return store.add('review',content_version_id=c['id'],product_version_id=p['id'],verdict=verdict,findings=findings,approved=False,rule_version=RULE_VERSION,evidence_digest=digest,created_at=now())

def create_content(store,payload,generated=None):
    p=entity(store,'product',payload['product_version_id'])
    require(p['id']==current_product(store)['id'],'请选择当前资料版本')
    blocks,meta=generated if generated is not None else generate(payload['brief'],p['facts'],payload['provider_mode'])
    c=store.add('content',content_id=uid('content-group'),version=1,product_version_id=p['id'],brief=payload['brief'],blocks=blocks,rendered_text=render(blocks,p),provider_meta=meta,status='DRAFT')
    check_content(store,c)
    task=store.task('content_generation',status='degraded' if meta['fallback_reason'] else 'success',mode=meta['provider_mode'])
    task.update(logical_key=c['content_id'],content_id=c['content_id'])
    store.put('task',task)
    return decorated(store,c)

def edit_content(store,key,payload):
    c=latest(store,key)
    expected(c,payload['expected_version'])
    blocks=payload['blocks']
    require(sum(len(x.get('text','')) for x in blocks)<=10000,'内容超过10000字','VALIDATION',422)
    # All manually edited prose explicitly becomes review_text.
    blocks=[dict(b,type='review_text') if b['type']=='copy' else b for b in blocks]
    new=dict(c,id=uid('content'),version=c['version']+1,blocks=blocks,status='DRAFT')
    new['rendered_text']=render(blocks,entity(store,'product',c['product_version_id']))
    store.put('content',new)
    check_content(store,new)
    # Mark logical generation task intervention, without inventing additional automated task.
    for task in reversed(store.rows('task')):
        if task['kind']=='content_generation' and task.get('content_id')==c['content_id']:
            task['human_modified']=True;store.put('task',task);break
    return decorated(store,new)

def approval(store,key,payload,actor):
    c=latest(store,key)
    review=entity(store,'review',payload['review_id'])
    require(review['content_version_id']==c['id'],'审核不对应最新内容版本')
    require(review['verdict']!='BLOCK','阻断内容不能批准')
    require(c['product_version_id']==current_product(store)['id'],'资料已更新，须重新生成内容')
    require(review['rule_version']==RULE_VERSION,'规则版本已变更')
    if not review['approved']:
        review.update(approved=True,approver_session_id=actor,approved_at=now(),comment=payload['comment'])
        store.put('review',review)
        store.task('approval',mode='human',eligible=False)
    return review

def publish(store,payload):
    c=entity(store,'content',payload['content_version_id'])
    r=entity(store,'review',payload['review_id'])
    require(latest(store,c['content_id'])['id']==c['id'],'旧内容版本不可发布')
    require(c['product_version_id']==current_product(store)['id'],'资料已更新，旧批准失效')
    require(r['content_version_id']==c['id'] and r['approved'] and r['verdict']!='BLOCK' and r['rule_version']==RULE_VERSION,'尚未获得当前版本的有效批准')
    digest=hashlib.sha256(json.dumps(c['blocks'],ensure_ascii=False,sort_keys=True).encode()).hexdigest()
    require(r.get('evidence_digest')==digest,'内容摘要与批准证据不一致')
    require(payload['channel']==c['brief']['channel'],'发布渠道必须与简报一致')
    existing=next((p for p in store.rows('publication') if p['content_version_id']==c['id'] and p['channel']==payload['channel']),None)
    if existing:return existing
    return store.add('publication',content_version_id=c['id'],review_id=r['id'],channel=payload['channel'],status='UNKNOWN' if payload['simulate_unknown'] else 'SIMULATED_SUCCESS',simulated=True,receipt=uid('SIMULATED'),created_at=now())
