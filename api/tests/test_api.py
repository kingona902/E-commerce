import uuid
import pytest
from fastapi.testclient import TestClient
from api.app.main import create_app

@pytest.fixture
def demo(tmp_path):
    app=create_app('sqlite:///'+(tmp_path/'test.sqlite').as_posix())
    with TestClient(app) as c:
        auth=c.post('/api/v1/auth/login',json={'code':'demo-2026'}).json()
        c.headers.update({'X-CSRF-Token':auth['data']['csrf_token'],'X-Run-Id':auth['meta']['run_id']})
        yield c
    app.state.engine.dispose()

def post(c,path,payload=None,key=None,status=200):
    response=c.post('/api/v1'+path,json=payload or {},headers={'Idempotency-Key':key or str(uuid.uuid4())})
    assert response.status_code==status,response.text
    return response.json()

def get(c,path):
    response=c.get('/api/v1'+path)
    assert response.status_code==200,response.text
    return response.json()['data']

def generate(c):
    return post(c,'/contents',{'product_version_id':get(c,'/products/current')['id'],'brief':{'target_customer':'物业采购','channel':'douyin','goal':'收集批量需求','format':'video'},'provider_mode':'template'})['data']

def approved(c):
    content=generate(c)
    review=post(c,f"/contents/{content['content_id']}/approval",{'review_id':content['review']['id']})['data']
    return content,review

def test_seed_metrics(demo):
    m=get(demo,'/metrics')
    assert m['totals']=={'T':13,'E':4,'D':1,'C':120000,'S':200000,'G':1000000,'A':6,'N':10,'human_nodes':3,'raw_touches':15}
    assert m['metrics']['automation_rate']['value']==.6
    assert len(get(demo,'/metrics/effective_rate/details')['rows'])==13

def test_auth_csrf_and_actor_rejected(demo):
    c=demo
    old=c.headers.pop('X-CSRF-Token')
    post(c,'/demo/reset',{'confirmation':'RESET','expected_run_id':c.headers['X-Run-Id']},status=403)
    c.headers['X-CSRF-Token']=old
    post(c,'/conversations',{'publication_id':'publication-seed','actor':'human'},status=422)
    c.cookies.clear()
    assert c.get('/api/v1/leads').status_code==401

def test_content_and_publication_idempotency(demo):
    c,r=approved(demo)
    payload={'content_version_id':c['id'],'review_id':r['id'],'channel':'douyin'}
    one=post(demo,'/publications',payload,key='one')
    assert post(demo,'/publications',payload,key='one')==one
    assert post(demo,'/publications',payload,key='other')['data']['id']==one['data']['id']
    post(demo,'/publications',dict(payload,channel='xiaohongshu'),key='one',status=409)
    post(demo,f"/contents/{c['id']}/versions",{'expected_version':1,'blocks':[{'type':'copy','text':'100%有效，无毒无害'}]})
    post(demo,'/publications',payload,status=409)
    current=get(demo,'/contents/'+c['id'])
    assert current['review']['verdict']=='BLOCK'
    post(demo,'/contents/'+c['id']+'/approval',{'review_id':current['review']['id']},status=409)

def test_product_versions_invalidate_approval(demo):
    c,r=approved(demo)
    p=get(demo,'/products/current')
    new=post(demo,'/products/versions',{**{k:p[k] for k in ('name','specification','quote_policy','usage')},'moq':200,'expected_version':1})['data']
    assert new['version']==2
    assert '200 瓶' in generate(demo)['rendered_text']
    assert '100 瓶' in get(demo,'/contents/'+c['id'])['rendered_text']
    post(demo,'/publications',{'content_version_id':c['id'],'review_id':r['id'],'channel':'douyin'},status=409)

def test_qualification_deal_void_closed_loop(demo):
    l=post(demo,'/leads/lead-05/qualification',{'expected_version':1,'valid':True,'contact_verified':True,'need_present':True,'in_scope':True,'reason':'操作员确认物业采购需求'})['data']
    assert l['qualification']=='valid'
    assert get(demo,'/metrics')['totals']['E']==5
    payload={'amount_cents':300000,'signed_at':'2026-12-08'}
    deal=post(demo,'/leads/lead-05/deals',payload,key='sign')['data']
    post(demo,'/leads/lead-05/deals',payload,key='sign')
    post(demo,'/leads/lead-05/deals',payload,key='second-click')
    totals=get(demo,'/metrics')['totals'];assert (totals['D'],totals['S'])==(2,500000)
    post(demo,'/leads/lead-05/qualification',{'expected_version':2,'valid':False,'contact_verified':True,'need_present':False,'in_scope':True,'reason':'撤销'},status=409)
    post(demo,'/deals/'+deal['id']+'/void',{'reason':'演示作废'})
    totals=get(demo,'/metrics')['totals'];assert (totals['D'],totals['S'])==(1,200000)

def test_chat_handoff_capture_dedup_and_consent(demo):
    c=post(demo,'/conversations',{'publication_id':'publication-seed'})['data']
    path='/conversations/'+c['id']
    c=post(demo,path+'/messages',{'client_message_id':'m1','text':'多少钱？破损如何赔付？'})['data']
    assert c['state']=='WAITING_HUMAN'
    n=len(c['messages'])
    c=post(demo,path+'/messages',{'client_message_id':'m2','text':'我还需要100瓶'})['data']
    assert len(c['messages'])==n+1
    c=post(demo,path+'/handoff',{'action':'takeover','expected_version':c['version']})['data']
    c=post(demo,path+'/messages',{'client_message_id':'m3','text':'销售为您核实报价','role':'human'})['data']
    cap={'contact_key':'contact-demo-05','consent':True,'summary':'采购100瓶','contact_verified':True}
    assert post(demo,path+'/capture',cap)['data']['deduplicated']
    assert get(demo,'/metrics')['totals']['T']==13
    post(demo,path+'/capture',dict(cap,identity_name='冲突姓名'),status=409)
    post(demo,path+'/capture',dict(cap,contact_key='contact-demo-new'))
    assert get(demo,'/metrics')['totals']['T']==14
    post(demo,'/leads/lead-01/consent',{'consent':False,'expected_version':1})
    f=next(f for f in get(demo,'/followups') if f['lead_id']=='lead-01')
    assert f['state']=='cancelled'
    post(demo,'/followups/'+f['id']+'/complete',{'expected_version':f['version'],'note':'不能完成'},status=409)

def test_reset_and_persistence(demo):
    old=demo.headers['X-Run-Id']
    data=post(demo,'/demo/reset',{'confirmation':'RESET','expected_run_id':old})
    post(demo,'/conversations',{'publication_id':'publication-seed'},status=409)
    demo.headers['X-Run-Id']=data['meta']['run_id']
    assert get(demo,'/metrics')['totals']['T']==13
    assert get(demo,'/metrics')['totals']['A']==6
    assert data['meta']['run_id']!=old

def test_unknown_reconcile_and_remote_fallback(demo,monkeypatch):
    monkeypatch.delenv('MODEL_API_KEY',raising=False)
    c=post(demo,'/contents',{'product_version_id':'product-v1','brief':{'target_customer':'酒店采购','channel':'douyin','goal':'获取咨询','format':'article'},'provider_mode':'remote'})['data']
    assert c['provider_meta']['fallback_reason']=='remote_not_configured'
    assert c['provider_meta']['provider_mode']=='template'
    r=post(demo,'/contents/'+c['id']+'/approval',{'review_id':c['review']['id']})['data']
    pub=post(demo,'/publications',{'content_version_id':c['id'],'review_id':r['id'],'channel':'douyin','simulate_unknown':True})['data']
    assert pub['status']=='UNKNOWN'
    post(demo,'/conversations',{'publication_id':pub['id']},status=409)
    assert post(demo,'/publications/'+pub['id']+'/reconcile')['data']['status']=='SIMULATED_SUCCESS'

def test_zero_denominators(demo):
    from api.app.db import Record,State
    from sqlalchemy import delete
    with demo.app.state.session_factory.begin() as db:
        run=db.get(State,'active').value['run_id']
        db.execute(delete(Record).where(Record.run_id==run,Record.kind.in_(['lead','deal','task'])))
    values=get(demo,'/metrics')['metrics']
    assert values['effective_rate']['value'] is None
    assert values['acquisition_cost']['value'] is None
    assert values['automation_rate']['value'] is None

def test_reset_rejects_late_generation(demo,monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from api.app import content
    entered,release=Event(),Event()
    original=content.generate
    def slow(*args):
        entered.set()
        assert release.wait(3)
        return original(*args)
    monkeypatch.setattr(content,'generate',slow)
    payload={'product_version_id':'product-v1','brief':{'target_customer':'采购','channel':'douyin','goal':'咨询','format':'article'}}
    old=demo.headers['X-Run-Id']
    with ThreadPoolExecutor() as pool:
        result=pool.submit(lambda:demo.post('/api/v1/contents',json=payload,headers={'Idempotency-Key':'slow'}))
        assert entered.wait(3)
        reset=post(demo,'/demo/reset',{'confirmation':'RESET','expected_run_id':old})
        release.set()
        assert result.result(4).status_code==409
    demo.headers['X-Run-Id']=reset['meta']['run_id']
    assert len(get(demo,'/contents'))==1

@pytest.mark.parametrize('text,verdict',[('100% 有效','BLOCK'),('500 元','REVIEW'),('无毒无害','REVIEW'),('最近一次咨询','REVIEW')])
def test_fact_units_and_free_text_review(demo,text,verdict):
    c=generate(demo)
    edited=post(demo,'/contents/'+c['id']+'/versions',{'expected_version':1,'blocks':[{'type':'fact_ref','fact_id':'moq'},{'type':'review_text','text':text}]})['data']
    assert edited['review']['verdict']==verdict

def test_unknown_fact_blocks(demo):
    c=generate(demo)
    edited=post(demo,'/contents/'+c['id']+'/versions',{'expected_version':1,'blocks':[{'type':'fact_ref','fact_id':'invented'}]})['data']
    assert edited['review']['verdict']=='BLOCK'

def test_remote_invalid_json_falls_back(monkeypatch):
    from api.app.adapter import generate
    import httpx
    for key in ('MODEL_API_BASE','MODEL_API_KEY','MODEL_NAME'):monkeypatch.setenv(key,'test')
    class FakeClient:
        def __init__(self,*args,**kwargs):pass
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def post(self,*args,**kwargs):raise ValueError('bad json secret must not leak')
    monkeypatch.setattr(httpx,'Client',FakeClient)
    _,meta=generate({'target_customer':'采购','channel':'douyin','goal':'咨询','format':'article'},[],'remote')
    assert meta['provider_mode']=='template'
    assert meta['fallback_reason']=='remote_ValueError'

def test_static_and_database_restart(tmp_path):
    dist=tmp_path/'dist';dist.mkdir();(dist/'index.html').write_text('<h1>offline demo</h1>')
    url='sqlite:///'+(tmp_path/'restart.sqlite').as_posix()
    app=create_app(url,dist)
    with TestClient(app) as c:
        run=c.get('/api/v1/demo').json()['meta']['run_id']
        assert 'offline demo' in c.get('/content').text
        assert c.get('/health').status_code==200
    app.state.engine.dispose()
    app2=create_app(url,dist)
    with TestClient(app2) as c:
        assert c.get('/api/v1/demo').json()['meta']['run_id']==run
    app2.state.engine.dispose()
