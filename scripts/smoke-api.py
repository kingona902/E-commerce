"""Run against a disposable/resettable local demo; performs real synthetic writes."""
import argparse
import uuid
import httpx

p = argparse.ArgumentParser()
p.add_argument('--base', default='http://127.0.0.1:8080')
p.add_argument('--code', default='demo-2026')
a = p.parse_args()
c = httpx.Client(base_url=a.base, timeout=20, trust_env=False)
login = c.post('/api/v1/auth/login', json={'code': a.code})
login.raise_for_status()
csrf = login.json()['data']['csrf_token']
run = c.get('/api/v1/demo').json()['data']['run_id']

def post(path, data):
    global run
    r = c.post('/api/v1' + path, json=data, headers={'X-CSRF-Token': csrf, 'X-Run-Id': run, 'Idempotency-Key': str(uuid.uuid4())})
    if r.is_error:
        raise RuntimeError(f'{path}: {r.status_code} {r.text}')
    run = r.json()['meta']['run_id']
    return r.json()['data']

def get(path):
    r = c.get('/api/v1' + path)
    r.raise_for_status()
    return r.json()['data']

post('/demo/reset', {'confirmation': 'RESET', 'expected_run_id': run})
assert get('/metrics')['totals']['E'] == 4
product = get('/products/current')
content = post('/contents', {'product_version_id': product['id'], 'brief': {'target_customer': '物业采购负责人', 'channel': 'douyin', 'goal': '收集批量询价需求', 'format': 'video'}, 'provider_mode': 'template'})
review = post(f"/contents/{content['content_id']}/approval", {'review_id': content['review']['id'], 'comment': '人工核验演示资料'})
pub = post('/publications', {'content_version_id': content['id'], 'review_id': review['id'], 'channel': 'douyin'})
chat = post('/conversations', {'publication_id': pub['id']})
chat = post(f"/conversations/{chat['id']}/messages", {'client_message_id': str(uuid.uuid4()), 'text': '起订量是多少？'})
assert len(chat['messages']) >= 2
lead = get('/leads/lead-05')
post(f"/conversations/{chat['id']}/capture", {'contact_key': lead['contact_key'], 'consent': True, 'summary': '物业批量询价需求', 'contact_verified': True})
lead = get('/leads/lead-05')
lead = post('/leads/lead-05/qualification', {'expected_version': lead['version'], 'valid': True, 'contact_verified': True, 'need_present': True, 'in_scope': True, 'reason': '已人工确认需求'})
task = next(t for t in get('/followups') if t['lead_id'] == lead['id'] and t['state'] == 'pending')
post(f"/followups/{task['id']}/complete", {'expected_version': task['version'], 'note': '资料已人工核验，模拟完成报价跟进'})
post('/leads/lead-05/deals', {'amount_cents': 300000, 'signed_at': '2026-12-08', 'note': '模拟签约'})
t = get('/metrics')['totals']
assert (t['T'], t['E'], t['D'], t['S']) == (13, 5, 2, 500000), t
print('PASS live API full loop:', t)
post('/demo/reset', {'confirmation': 'RESET', 'expected_run_id': run})
print('PASS restored baseline')
