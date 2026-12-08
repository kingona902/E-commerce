"""Read-only current-run analytics and explicit safe Power BI table projection."""
from collections import Counter
from .metrics import compute_metrics, CALCULATION_VERSION
from .db import now, SCHEMA_VERSION


def analytics(store):
    bundle=compute_metrics(store)
    leads=store.rows('lead')
    valid={l['id'] for l in leads if l['qualification']=='valid'}
    signed_by_lead = Counter()
    for deal in store.rows('deal'):
        if deal['status'] == 'active' and deal['lead_id'] in valid:
            signed_by_lead[deal['lead_id']] += deal['amount_cents']
    followed={f['lead_id'] for f in store.rows('followup') if f['state']=='completed' and f['lead_id'] in valid}
    pubs={p['id']:p for p in store.rows('publication')}
    channels={}
    for lead in leads:
        channel=pubs.get(lead.get('publication_id'),{}).get('channel') or 'unknown'
        row=channels.setdefault(channel,dict(channel=channel,total=0,effective=0,deal_customers=0,signed_cents=0))
        row['total']+=1
        row['effective']+=int(lead['id'] in valid)
        lead_id = lead['id']
        row['deal_customers'] += int(lead_id in signed_by_lead)
        row['signed_cents'] += signed_by_lead[lead_id]
    tasks=Counter((t['kind'],t['status']) for t in store.rows('task'))
    pending=[t['id'] for t in store.rows('human_todo') if t['state']=='pending']
    unfollowed=sorted(valid-followed)
    totals=bundle['totals']
    return dict(calculation_version=CALCULATION_VERSION,totals=totals,
        funnel=[{'stage':stage,'label':label,'value':value} for stage,label,value in [('total','去重留资',totals['T']),('effective','人工确认有效',totals['E']),('followed','有效且已完成跟进',len(followed)),('deal','有效且已签约',totals['D'])]],
        channels=sorted(channels.values(),key=lambda row:row['channel']),
        tasks=[dict(kind=kind,status=status,count=count) for (kind,status),count in sorted(tasks.items())],
        pending=dict(human_todos=len(pending),unfollowed_effective=len(unfollowed),human_todo_ids=pending,unfollowed_lead_ids=unfollowed))

# Explicit flat field allowlists avoid accidentally exporting future credentials,
# nested message text, model configuration or operator session identifiers.
TABLES={
    'leads':('lead','id contact_key identity_name summary contact_verified need_present in_scope qualification consent publication_id version'),
    'publications':('publication','id content_version_id review_id channel status simulated receipt created_at'),
    'conversations':('conversation','id publication_id lead_id state version summary'),
    'followups':('followup','id lead_id kind state note version completed_at'),
    'deals':('deal','id lead_id amount_cents signed_at status simulated note void_reason voided_at created_at'),
    'expenses':('expense','id category amount_cents'),
    'tasks':('task','id kind status mode human_modified automation_eligible logical_key content_id created_at'),
    'campaigns':('campaign','id name target_amount_cents start end'),
}

def powerbi_export(store):
    campaign=store.rows('campaign')[0]
    tables={}
    for name,(kind,fields) in TABLES.items():
        tables[name]=[dict({key:row.get(key) for key in fields.split()},run_id=store.run_id,campaign_id=campaign['id']) for row in store.rows(kind)]
    return dict(tables=tables,export_meta=dict(schema_version=SCHEMA_VERSION,calculation_version=CALCULATION_VERSION,run_id=store.run_id,campaign_id=campaign['id'],generated_at=now(),currency='CNY',money_unit='cents',demo=True,simulated=True))
