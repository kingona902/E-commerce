"""Local single-worker demo application. Run: uvicorn api.app.main:app."""
import hashlib
import json
import os
import secrets
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from pydantic import ValidationError
from sqlalchemy import select
from . import schemas as s, content, crm, metrics
from .adapter import configured
from . import adapter
from .analytics import analytics, powerbi_export
from .consultation import safe_question
from .db import connect, State, Store, Command, OperatorSession, uid, SCHEMA_VERSION
from .demo import seed, demo_info
from .errors import DomainError, require, entity

ROOT=Path(__file__).resolve().parents[2]

def create_app(database_url=None, static_dir=None):
    db_path=ROOT/'api'/'data'/'demo.sqlite3'
    if database_url is None:
        db_path.parent.mkdir(parents=True,exist_ok=True)
        database_url=os.getenv('DATABASE_URL',f'sqlite:///{db_path.as_posix()}')
    engine,factory=connect(database_url)
    with factory.begin() as db:
        schema=db.get(State,'schema')
        require(not schema or schema.value['version']==SCHEMA_VERSION,'数据库schema版本不支持')
        if not db.get(State,'active'):seed(db)
    app=FastAPI(title='百源堂合成演示 API',version='2.0.0',docs_url=None,redoc_url=None)
    app.state.engine=engine;app.state.session_factory=factory
    app.state.command_lock=threading.RLock()
    access_code=os.getenv('DEMO_ACCESS_CODE','demo-2026')

    def meta(db):
        active=db.get(State,'active').value
        return dict(run_id=active['run_id'],data_revision=active['revision'],demo=True)

    def operator(db,request):
        token=request.cookies.get('demo_session','')
        session=db.get(OperatorSession,token)
        if session and session.expires>int(time.time()):return session
        return None

    def origin_check(request):
        origin=request.headers.get('origin')
        if origin:
            parsed=urlsplit(origin)
            require(parsed.netloc==request.headers.get('host') and parsed.scheme in ('http','https'),'请求来源不匹配','CSRF',403)
        require(request.headers.get('sec-fetch-site') not in ('cross-site',),'跨站请求被拒绝','CSRF',403)

    @app.exception_handler(DomainError)
    async def domain_error(request,exc):
        with factory() as db:
            return JSONResponse(status_code=exc.status,content={'error':{'code':exc.code,'message':exc.message,'request_id':uid('request')},'meta':meta(db)})

    @app.exception_handler(HTTPException)
    async def http_error(request,exc):
        return await domain_error(request,DomainError(exc.status_code,'HTTP_ERROR',str(exc.detail)))

    @app.exception_handler(RequestValidationError)
    async def request_error(request,exc):
        return await domain_error(request,DomainError(422,'VALIDATION','请求参数不正确'))

    def get_route(path, fn, public=False):
        async def route(request:Request):
            with factory() as db:
                if not public:require(operator(db,request) is not None,'请先使用本地访问码登录','UNAUTHORIZED',401)
                store=Store(db,meta(db)['run_id'])
                return {'data':fn(store,request,db),'meta':meta(db)}
        app.add_api_route('/api/v1'+path,route,methods=['GET'])

    def post_route(path,model,fn):
        async def route(request:Request):
            raw=await request.body()
            require(len(raw)<=100000,'请求体过大','VALIDATION',422)
            try:payload=model.model_validate_json(raw or b'{}').model_dump()
            except ValidationError as exc:
                raise DomainError(422,'VALIDATION','; '.join(f"{'.'.join(map(str,e['loc']))}: {e['msg']}" for e in exc.errors()))
            generated = None
            prepared = None
            remote_message = path == '/conversations/{id}/messages' and payload['provider_mode']=='remote' and payload['role']=='customer'
            if path == '/contents' or remote_message:
                # Validate authority before spending model budget. Snapshot facts, then
                # release the DB transaction and event loop while remote work runs.
                with factory() as before_db:
                    actor_before=operator(before_db,request)
                    require(actor_before is not None,'请先登录','UNAUTHORIZED',401)
                    origin_check(request)
                    require(secrets.compare_digest(request.headers.get('X-CSRF-Token',''),actor_before.csrf),'CSRF校验失败','CSRF',403)
                    before_meta=meta(before_db)
                    require(request.headers.get('X-Run-Id')==before_meta['run_id'],'演示运行已变化','STALE_RUN')
                    require(bool(request.headers.get('Idempotency-Key')),'必须提供Idempotency-Key','VALIDATION',422)
                    snapshot=Store(before_db,before_meta['run_id'])
                    if path == '/contents':
                        facts=entity(snapshot,'product',payload['product_version_id'])['facts']
                    else:
                        conversation=entity(snapshot,'conversation',request.path_params['id'])
                        product=content.current_product(snapshot)
                        facts=product['facts']
                        already=next((m for m in conversation['messages'] if m['id']==payload['client_message_id']),None)
                        if already:
                            require(already['text']==payload['text'] and already['role']==payload['role'],'消息ID已用于不同内容')
                    cached=before_db.scalar(select(Command).where(Command.run_id==before_meta['run_id'],Command.command==request.url.path,Command.key==request.headers['Idempotency-Key']))
                    if cached:
                        digest=hashlib.sha256(json.dumps(payload,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
                        require(cached.payload_hash==digest,'幂等键已用于不同请求','IDEMPOTENCY_CONFLICT')
                        return cached.response
                if path == '/contents':
                    generated=await run_in_threadpool(content.generate,payload['brief'],facts,payload['provider_mode'])
                elif not already and conversation['state']=='BOT' and safe_question(payload['text']):
                    history=[{'id':m['id'],'text':m['text']} for m in conversation['messages'] if m['role']=='customer'][-5:]
                    history.append({'id':payload['client_message_id'],'text':payload['text']})
                    candidate,provider_meta=await run_in_threadpool(adapter.consult,facts,history)
                    prepared=dict(candidate=candidate,meta=provider_meta,version=conversation['version'],product_version_id=product['id'])
            with app.state.command_lock, factory.begin() as db:
                actor=operator(db,request)
                require(actor is not None,'请先使用本地访问码登录','UNAUTHORIZED',401)
                origin_check(request)
                require(secrets.compare_digest(request.headers.get('X-CSRF-Token',''),actor.csrf),'CSRF校验失败','CSRF',403)
                active=db.get(State,'active')
                run_id=active.value['run_id']
                require(request.headers.get('X-Run-Id')==run_id,'演示运行已变化，请刷新','STALE_RUN')
                key=request.headers.get('Idempotency-Key','')
                require(1<=len(key)<=200,'必须提供Idempotency-Key','VALIDATION',422)
                command=request.url.path
                digest=hashlib.sha256(json.dumps(payload,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
                old=db.scalar(select(Command).where(Command.run_id==run_id,Command.command==command,Command.key==key))
                if old:
                    require(old.payload_hash==digest,'幂等键已用于不同请求','IDEMPOTENCY_CONFLICT')
                    return old.response
                store=Store(db,run_id)
                if path == '/contents':result=content.create_content(store,payload,generated)
                elif remote_message:result=crm.message(store,request.path_params['id'],payload,prepared)
                else:result=fn(store,payload,request,actor,db)
                active=db.get(State,'active')
                active.value=dict(active.value,revision=active.value['revision']+1)
                Store(db,active.value['run_id']).audit(command,result.get('id','') if isinstance(result,dict) else '',actor.actor_id,after={'request_id':uid('request')})
                response={'data':result,'meta':meta(db)}
                db.add(Command(run_id=run_id,command=command,key=key,payload_hash=digest,response=response))
                return response
        app.add_api_route('/api/v1'+path,route,methods=['POST'])

    @app.post('/api/v1/auth/login')
    async def login(request:Request):
        origin_check(request)
        try:payload=s.Login.model_validate_json(await request.body())
        except ValidationError:raise DomainError(422,'VALIDATION','访问码格式不正确')
        # Default credential is intentionally only available on loopback local demo.
        host=request.client.host if request.client else ''
        if 'DEMO_ACCESS_CODE' not in os.environ:
            require(host in ('127.0.0.1','::1','localhost','testclient'),'非本地访问必须配置DEMO_ACCESS_CODE','LOCAL_ONLY',403)
        require(secrets.compare_digest(payload.code,access_code),'访问码不正确','UNAUTHORIZED',401)
        token,csrf=secrets.token_urlsafe(32),secrets.token_urlsafe(32)
        actor=uid('operator')
        with factory.begin() as db:
            db.add(OperatorSession(token=token,csrf=csrf,actor_id=actor,expires=int(time.time())+43200))
            response=JSONResponse({'data':{'csrf_token':csrf,'actor_id':actor},'meta':meta(db)})
            response.set_cookie('demo_session',token,httponly=True,samesite='strict',secure=request.url.scheme=='https',max_age=43200,path='/')
            return response

    def session_info(store,request,db):
        actor=operator(db,request)
        return dict(authenticated=True,csrf_token=actor.csrf,actor_id=actor.actor_id) if actor else dict(authenticated=False)
    get_route('/auth/session',session_info,True)
    get_route('/health',lambda *_:dict(status='ok',schema_version=SCHEMA_VERSION),True)
    get_route('/demo',lambda st,*_:demo_info(st.run_id,configured()),True)
    post_route('/auth/logout',s.Empty,lambda st,p,r,a,db:(db.delete(a) or {'logged_out':True}))
    def reset(st,p,r,a,db):
        require(p['expected_run_id']==st.run_id,'运行ID已变化')
        return demo_info(seed(db),configured())
    post_route('/demo/reset',s.Reset,reset)
    get_route('/products/current',lambda st,*_:content.current_product(st))
    get_route('/products/versions',lambda st,*_:st.rows('product'))
    post_route('/products/versions',s.ProductInput,lambda st,p,*_:content.update_product(st,p))
    get_route('/contents',lambda st,*_:[content.decorated(st,c) for c in st.rows('content') if content.latest(st,c['content_id'])['id']==c['id']])
    def content_detail(st,r,db):
        c=content.latest(st,r.path_params['id'])
        return dict(content.decorated(st,c),versions=[content.decorated(st,x) for x in st.rows('content') if x['content_id']==c['content_id']])
    get_route('/contents/{id}',content_detail)
    get_route('/contents/{id}/export',lambda st,r,db:{'markdown':'# 合成演示内容（不可作为实际使用或采购依据）\n\n审核状态：'+content.decorated(st,content.latest(st,r.path_params['id']))['status']+'\n\n'+content.latest(st,r.path_params['id'])['rendered_text']})
    post_route('/contents',s.Generate,lambda st,p,*_:content.create_content(st,p))
    post_route('/contents/{id}/versions',s.ContentEdit,lambda st,p,r,*_:content.edit_content(st,r.path_params['id'],p))
    def check(st,p,r,*_):
        c=entity(st,'content',p['content_version_id'])
        require(content.latest(st,r.path_params['id'])['content_id']==c['content_id'],'内容版本不属于此内容')
        return content.check_content(st,c)
    post_route('/contents/{id}/checks',s.Check,check)
    post_route('/contents/{id}/approval',s.Approval,lambda st,p,r,a,db:content.approval(st,r.path_params['id'],p,a.actor_id))
    post_route('/publications',s.Publish,lambda st,p,*_:content.publish(st,p))
    get_route('/publications',lambda st,*_:st.rows('publication'))
    get_route('/publications/{id}',lambda st,r,db:entity(st,'publication',r.path_params['id']))
    def reconcile(st,p,r,*_):
        pub=entity(st,'publication',r.path_params['id']);pub['status']='SIMULATED_SUCCESS';return st.put('publication',pub)
    post_route('/publications/{id}/reconcile',s.Empty,reconcile)
    post_route('/conversations',s.ConversationInput,lambda st,p,*_:crm.create_conversation(st,p))
    get_route('/conversations',lambda st,*_:st.rows('conversation'))
    get_route('/conversations/{id}',lambda st,r,db:entity(st,'conversation',r.path_params['id']))
    for suffix,model,fn in [('messages',s.MessageInput,crm.message),('handoff',s.Handoff,crm.handoff),('capture',s.Capture,crm.capture)]:
        post_route('/conversations/{id}/'+suffix,model,lambda st,p,r,a,db,fn=fn:fn(st,r.path_params['id'],p))
    get_route('/leads',lambda st,*_:st.rows('lead'))
    def lead_detail(st,r,db):
        lead=entity(st,'lead',r.path_params['id'])
        return dict(lead,**{name:[x for x in st.rows(kind) if x.get('lead_id')==lead['id']] for name,kind in [('touches','touch'),('deals','deal'),('followups','followup'),('conversations','conversation')]})
    get_route('/leads/{id}',lead_detail)
    for suffix,model,fn in [('qualification',s.Qualification,crm.qualify),('consent',s.Consent,crm.consent),('deals',s.DealInput,crm.deal)]:
        post_route('/leads/{id}/'+suffix,model,lambda st,p,r,a,db,fn=fn:fn(st,r.path_params['id'],p))
    get_route('/followups',lambda st,*_:st.rows('followup'))
    post_route('/followups/{id}/complete',s.Complete,lambda st,p,r,*_:crm.complete(st,r.path_params['id'],p))
    get_route('/deals',lambda st,*_:st.rows('deal'))
    post_route('/deals/{id}/void',s.Void,lambda st,p,r,*_:crm.void(st,r.path_params['id'],p))
    get_route('/analytics',lambda st,*_:analytics(st))
    get_route('/exports/powerbi',lambda st,*_:powerbi_export(st))
    get_route('/metrics',lambda st,*_:metrics.compute_metrics(st))
    get_route('/metrics/{metric}/details',lambda st,r,db:metrics.details(st,r.path_params['metric']))
    get_route('/audit',lambda st,*_:st.rows('audit'))
    get_route('/tasks',lambda st,*_:st.rows('task'))
    get_route('/human-todos',lambda st,*_:st.rows('human_todo'))

    dist=Path(static_dir) if static_dir else ROOT/'web'/'dist'
    @app.get('/health')
    async def health():
        with factory() as db:
            return {'data':{'status':'ok','schema_version':SCHEMA_VERSION},'meta':meta(db)}
    if dist.is_dir():
        if (dist/'assets').is_dir():app.mount('/assets',StaticFiles(directory=dist/'assets'),name='assets')
        @app.get('/{path:path}')
        async def spa(path:str):
            require(not path.startswith('api/'),'API路由不存在','NOT_FOUND',404)
            target=(dist/path).resolve()
            if target.is_relative_to(dist.resolve()) and target.is_file():return FileResponse(target)
            return FileResponse(dist/'index.html')
    return app

app=create_app()
