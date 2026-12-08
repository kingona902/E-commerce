import hashlib
import json
from .db import State, Store, uid, now, SCHEMA_VERSION

SEED_VERSION = 'v2.0'

def product_facts(p):
    return [{'fact_id': k, 'display': value, 'source': 'synthetic-card', 'status': 'demo'} for k, value in [('name', p['name']), ('specification', p['specification']), ('moq', f"{p['moq']} 瓶"), ('quote_policy', p['quote_policy']), ('usage', p['usage'])]]

def seed(session):
    run_id = uid('run')
    store = Store(session, run_id)
    product = dict(id='product-v1', version=1, name='演示产品 A', specification='500 mL/瓶', moq=100, quote_policy='需人工报价', usage='供演示的管道维护产品，实际适用范围须核验产品说明')
    product['facts'] = product_facts(product)
    store.put('product', product)
    store.put('campaign', dict(id='campaign-demo-01', name='物业采购演示活动', target_amount_cents=1000000, start='2026-12-01', end='2026-12-08'))
    store.put('publication', dict(id='publication-seed', content_version_id='content-seed-v1', review_id='review-seed', channel='douyin', status='SIMULATED_SUCCESS', simulated=True, receipt='DEMO-SEED'))
    store.put('content', dict(id='content-seed-v1', content_id='content-seed', version=1, product_version_id='product-v1', brief={'target_customer':'物业采购','channel':'douyin','goal':'获取采购咨询','format':'article'}, blocks=[{'type':'fact_ref','fact_id':'moq'}], rendered_text='演示产品 A · 起订量 100 瓶。不可作为实际使用或采购依据。', provider_meta={'provider_mode':'template','model':None,'prompt_version':'v2.0','latency_ms':0,'fallback_reason':None}, status='APPROVED'))
    store.put('review', dict(id='review-seed', content_version_id='content-seed-v1', verdict='PASS', findings=[], approved=True, rule_version='v2.0', approver_session_id='seed-operator', product_version_id='product-v1', evidence_digest=hashlib.sha256(json.dumps([{'type':'fact_ref','fact_id':'moq'}],ensure_ascii=False,sort_keys=True).encode()).hexdigest()))
    for i in range(1, 14):
        lead_id = f'lead-{i:02}'
        store.put('lead', dict(id=lead_id, contact_key=f'contact-demo-{i:02}', identity_name=f'演示采购 {i:02}', summary='物业批量采购，待销售确认需求', contact_verified=True, need_present=i<=4, in_scope=i<=4, qualification='valid' if i<=4 else 'pending' if i<=10 else 'invalid', consent=True, publication_id='publication-seed', version=1))
        cid = f'conversation-{i:02}'
        store.put('conversation', dict(id=cid, publication_id='publication-seed', lead_id=lead_id, state='BOT', version=1, messages=[{'id':f'message-seed-{i}', 'role':'customer','text':'我们是物业采购，请介绍批量采购信息。','source_fact_ids':[],'provider_mode':'human','created_at':now()}], summary='物业批量采购需求'))
        store.add('touch', lead_id=lead_id, conversation_id=cid, contact_key=f'contact-demo-{i:02}', consent=True, summary='合成历史留资', message_ids=[f'message-seed-{i}'], created_at=now())
        if i<=4:
            store.put('followup', dict(id=f'followup-{i:02}',lead_id=lead_id,kind='quote_followup',state='pending',note='',version=1))
    for i in (1,2):
        store.add('touch', lead_id=f'lead-{i:02}', conversation_id=f'conversation-{i:02}', contact_key=f'contact-demo-{i:02}',consent=True,summary='合成重复触点',message_ids=[],created_at=now())
    store.put('deal', dict(id='deal-seed',lead_id='lead-01',amount_cents=200000,signed_at='2026-12-03',status='active',simulated=True))
    store.put('expense', dict(id='expense-seed',category='合成活动费用',amount_cents=120000))
    for i in range(10):
        store.task(['content_generation','consultation_reply','requirement_summary','lead_merge','followup_generation'][i%5], status='success' if i<8 else 'failed',human_modified=6<=i<8)
    for i in range(3):
        store.task('manual_node',mode='human',eligible=False)
    previous=session.get(State,'active')
    if previous:
        store_old=Store(session,previous.value['run_id'])
        store_old.add('run_status',status='archived')
        previous.value={'run_id':run_id,'revision':1}
    else:
        session.add(State(key='active',value={'run_id':run_id,'revision':1}))
    if not session.get(State,'schema'):
        session.add(State(key='schema',value={'version':SCHEMA_VERSION}))
    session.flush()
    return run_id

def demo_info(run_id, remote=False):
    return dict(run_id=run_id,campaign_id='campaign-demo-01',seed_version=SEED_VERSION,demo_clock='2026-12-08',mode='template',remote_available=remote,simulated=True)
