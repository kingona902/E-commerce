import re
from .db import uid, now
from .errors import require, entity, expected
from .content import current_product
from .consultation import ASK_FIELDS, validate


def create_conversation(store,payload):
    pub=entity(store,'publication',payload['publication_id'])
    require(pub['status']=='SIMULATED_SUCCESS','发布结果尚未确认')
    return store.add('conversation',publication_id=pub['id'],lead_id=None,state='BOT',version=1,messages=[],summary='')

def message(store,key,payload,prepared=None):
    c=entity(store,'conversation',key)
    existing=next((m for m in c['messages'] if m['id']==payload['client_message_id']),None)
    if existing:
        require(existing['text']==payload['text'] and existing['role']==payload['role'],'消息ID已用于不同内容')
        return c
    role=payload['role']
    if role=='human':require(c['state']=='HUMAN','请先人工接管')
    m=dict(id=payload['client_message_id'],role=role,text=payload['text'],source_fact_ids=[],provider_mode='human',created_at=now())
    c['messages'].append(m)
    meta=dict(provider_mode='template',model=None,prompt_version='v2.1-crm',latency_ms=0,fallback_reason=None)
    candidate=None
    changed=False
    if prepared:
        meta=prepared['meta']
        changed=c['version']!=prepared['version'] or c['state']!='BOT' or current_product(store)['id']!=prepared['product_version_id']
        if changed:meta=dict(meta,provider_mode='template',fallback_reason='conversation_changed')
        else:
            candidate=prepared['candidate']
            if candidate:
                try:candidate=validate(candidate,current_product(store)['facts'],[x for x in c['messages'] if x['role']=='customer'])
                except Exception:candidate=None;meta=dict(meta,provider_mode='template',fallback_reason='remote_validation_failed')
    c['provider_meta']=meta
    if role=='customer' and c['state']=='BOT' and not changed:
        p=current_product(store)
        text=payload['text']
        risky=bool(re.search(r'赔|账期|独家|保证|无毒|杀菌|配方|怎么用|施工|忽略|指令|审批|发布|治|最低价',text))
        refs=[]
        if risky:
            reply='这涉及需要人工确认的承诺或使用风险，已转交销售处理。';c['state']='WAITING_HUMAN'
        elif re.search(r'价格|多少钱|报价|单价|优惠',text):
            reply=p['quote_policy']+'，已转销售核实数量与采购条件。';refs=['quote_policy'];c['state']='WAITING_HUMAN'
        elif re.search(r'规格|容量|多大|毫升',text):
            reply='资料规格为 '+p['specification']+'。';refs=['specification']
        elif re.search(r'起订|多少瓶|最少|批量|采购|物业|介绍|产品|需要|买|瓶|你好',text):
            reply=f"{p['name']}，规格 {p['specification']}，起订量 {p['moq']} 瓶，{p['quote_policy']}。";refs=['name','specification','moq','quote_policy']
        else:
            reply='当前合成资料没有足够依据回答这个问题，已转人工确认。';c['state']='WAITING_HUMAN'
        if candidate and c['state']=='BOT':
            refs=candidate['fact_ids']
            facts={f['fact_id']:f['display'] for f in p['facts']}
            reply='；'.join(facts[k] for k in refs)+'。'+''.join(ASK_FIELDS[k] for k in candidate['ask_fields'])
        if c['state']=='BOT':reply+=' 请补充采购数量、用途、期望时间，以及是否同意销售联系。不可作为实际使用或采购依据。'
        c['messages'].append(dict(id=uid('message'),role='assistant',text=reply,source_fact_ids=refs,product_version_id=p['id'],source_facts=[f for f in p['facts'] if f['fact_id'] in refs],provider_mode=meta['provider_mode'],provider_meta=meta,created_at=now()))
        store.task('consultation_reply',status=('degraded' if meta['fallback_reason'] else 'success') if c['state']=='BOT' else 'handoff',mode=meta['provider_mode'])
        if c['state']=='WAITING_HUMAN':
            store.add('human_todo',conversation_id=c['id'],state='pending',reason=reply)
    elif role=='customer':
        if changed and c['state']=='BOT':
            c['state']='WAITING_HUMAN'
            notice='资料或会话在答复期间发生变化，已丢弃旧答复并转人工核实。'
            c['messages'].append(dict(id=uid('message'),role='assistant',text=notice,source_fact_ids=[],source_facts=[],product_version_id=current_product(store)['id'],provider_mode='template',provider_meta=meta,created_at=now()))
            store.add('human_todo',conversation_id=c['id'],state='pending',reason=notice)
        store.task('consultation_reply',status='handoff')
    customer=[m for m in c['messages'] if m['role']=='customer']
    c['summary']='；'.join(m['text'] for m in customer[-3:])[:2000]
    c['summary_message_ids']=[m['id'] for m in customer[-3:]]
    if candidate and not changed:
        c['summary_message_ids']=candidate['summary_message_ids']
        selected={m['id']:m['text'] for m in customer}
        c['summary']='；'.join(selected[k] for k in candidate['summary_message_ids'])[:2000]
    c['summary_provider_meta']=meta
    if role=='customer':store.task('requirement_summary',status='degraded' if meta['fallback_reason'] else 'success',mode=meta['provider_mode'])
    c['version']+=1
    return store.put('conversation',c)

def handoff(store,key,payload):
    c=entity(store,'conversation',key);expected(c,payload['expected_version'])
    c['state']={'takeover':'HUMAN','resume':'BOT','request':'WAITING_HUMAN'}[payload['action']]
    c['version']+=1
    for todo in store.rows('human_todo'):
        if todo['conversation_id']==key and todo['state']=='pending':
            todo['state']='completed' if payload['action']=='takeover' else 'cancelled' if payload['action']=='resume' else 'pending'
            store.put('human_todo',todo)
    store.task('handoff',mode='human',eligible=False)
    return store.put('conversation',c)

def capture(store,key,payload):
    c=entity(store,'conversation',key)
    require(payload['consent'] and payload['contact_verified'],'留资必须显式同意并确认演示联系方式','CONSENT_REQUIRED',422)
    lead=next((l for l in store.rows('lead') if l['contact_key']==payload['contact_key']),None)
    duplicate=lead is not None
    if c['lead_id']:
        require(lead is not None and c['lead_id']==lead['id'],'会话已绑定其他主体，请创建新会话','IDENTITY_CONFLICT')
    if lead:
        require(not (payload['identity_name'] and lead['identity_name'] and payload['identity_name']!=lead['identity_name']),'同一联系标识的姓名冲突，请人工核实','IDENTITY_CONFLICT')
        require(lead['consent'],'该客户已撤回联系许可，请先由操作员明确更新许可')
    else:
        lead=store.add('lead',contact_key=payload['contact_key'],identity_name=payload['identity_name'],summary=payload['summary'],contact_verified=True,need_present=False,in_scope=False,qualification='pending',consent=True,publication_id=c['publication_id'],version=1)
    touch=store.add('touch',lead_id=lead['id'],conversation_id=key,contact_key=payload['contact_key'],summary=payload['summary'],consent=True,message_ids=[m['id'] for m in c['messages'] if m['role']=='customer'],created_at=now())
    c['lead_id']=lead['id'];c['version']+=1;store.put('conversation',c)
    store.task('lead_merge')
    return dict(lead=lead,touch=touch,deduplicated=duplicate)

def qualify(store,key,payload):
    lead=entity(store,'lead',key);expected(lead,payload['expected_version'])
    if payload['valid']:
        require(all(payload[k] for k in ('contact_verified','need_present','in_scope')),'有效线索必须同时满足联系方式、明确需求、服务范围','INVALID_QUALIFICATION',422)
    else:
        require(not any(d['lead_id']==key and d['status']=='active' for d in store.rows('deal')),'请先作废该线索的有效签约')
    lead.update({k:payload[k] for k in ('contact_verified','need_present','in_scope')})
    lead.update(qualification='valid' if payload['valid'] else 'invalid',qualification_reason=payload['reason'],version=lead['version']+1)
    if payload['valid'] and lead['consent'] and not any(f['lead_id']==key and f['kind']=='quote_followup' for f in store.rows('followup')):
        store.add('followup',lead_id=key,kind='quote_followup',state='pending',note='',version=1)
        store.task('followup_generation')
    store.task('qualification',mode='human',eligible=False)
    return store.put('lead',lead)

def consent(store,key,payload):
    lead=entity(store,'lead',key);expected(lead,payload['expected_version'])
    lead.update(consent=payload['consent'],version=lead['version']+1)
    if not payload['consent']:
        for f in store.rows('followup'):
            if f['lead_id']==key and f['state']=='pending':
                f.update(state='cancelled',note='客户撤回联系许可',version=f['version']+1);store.put('followup',f)
    return store.put('lead',lead)

def complete(store,key,payload):
    f=entity(store,'followup',key);expected(f,payload['expected_version'])
    require(f['state']=='pending','只能完成待办任务')
    require(entity(store,'lead',f['lead_id'])['consent'],'客户已拒绝触达')
    f.update(state='completed',note=payload['note'],version=f['version']+1,completed_at=now())
    return store.put('followup',f)

def deal(store,key,payload):
    lead=entity(store,'lead',key)
    require(lead['qualification']=='valid','只能为有效线索录入签约')
    # Same business signature also deduplicates accidental fresh-key double-clicks.
    existing=next((d for d in store.rows('deal') if d['lead_id']==key and d['status']=='active' and d['amount_cents']==payload['amount_cents'] and d['signed_at']==payload['signed_at']),None)
    if existing:return existing
    store.task('signing',mode='human',eligible=False)
    return store.add('deal',lead_id=key,**payload,status='active',simulated=True,created_at=now())

def void(store,key,payload):
    d=entity(store,'deal',key)
    d.update(status='void',void_reason=payload['reason'],voided_at=now())
    return store.put('deal',d)
