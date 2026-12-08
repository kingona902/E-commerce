from .errors import require

CALCULATION_VERSION='v2.0'

def compute_metrics(store):
    leads=store.rows('lead');effective=[l for l in leads if l['qualification']=='valid']
    effective_ids={l['id'] for l in effective}
    deals=[d for d in store.rows('deal') if d['status']=='active' and d['lead_id'] in effective_ids]
    expenses=store.rows('expense');tasks=store.rows('task')
    eligible=[t for t in tasks if t['automation_eligible']]
    auto=[t for t in eligible if t['status']=='success' and not t['human_modified']]
    campaign=store.rows('campaign')[0]
    totals=dict(T=len(leads),E=len(effective),D=len({d['lead_id'] for d in deals}),C=sum(e['amount_cents'] for e in expenses),S=sum(d['amount_cents'] for d in deals),G=campaign['target_amount_cents'],A=len(auto),N=len(eligible),human_nodes=len(tasks)-len(eligible),raw_touches=len(store.rows('touch')))
    specs={'effective_rate':('E','T','ratio','人工确认有效 / 全部去重留资主体'),'acquisition_cost':('C','E','cents','有效线索成本，活动费用 / 有效线索；不是成交客户CAC'),'conversion_rate':('D','E','ratio','至少一笔有效签约的有效线索 / 有效线索'),'achievement_rate':('S','G','ratio','未作废模拟签约金额 / 活动目标金额'),'automation_rate':('A','N','ratio','无需人工修改且成功完成 / 可自动任务；模板不等于LLM')}
    metrics={}
    for name,(n,d,unit,explanation) in specs.items():
        numerator,denominator=totals[n],totals[d]
        metrics[name]=dict(value=numerator/denominator if denominator else None,numerator=numerator,denominator=denominator,unit=unit,explanation=explanation if denominator else explanation+'；分母为0，暂无可计算值')
    return dict(calculation_version=CALCULATION_VERSION,totals=totals,metrics=metrics)

def details(store,metric):
    bundle=compute_metrics(store)
    require(metric in bundle['metrics'],'未知指标','NOT_FOUND',404)
    kinds={'effective_rate':['lead'],'acquisition_cost':['expense','lead'],'conversion_rate':['lead','deal'],'achievement_rate':['deal','campaign'],'automation_rate':['task']}
    rows=[dict(x,record_type=k) for k in kinds[metric] for x in store.rows(k)]
    active_leads={d['lead_id'] for d in store.rows('deal') if d['status']=='active'}
    for row in rows:
        k=row['record_type']
        n=d=False
        if metric=='effective_rate':n=row['qualification']=='valid';d=True
        elif metric=='acquisition_cost':n=k=='expense';d=k=='lead' and row['qualification']=='valid'
        elif metric=='conversion_rate':
            n=k=='lead' and row['qualification']=='valid' and row['id'] in active_leads
            d=k=='lead' and row['qualification']=='valid'
        elif metric=='achievement_rate':n=k=='deal' and row['status']=='active';d=k=='campaign'
        elif metric=='automation_rate':
            d=row['automation_eligible'];n=d and row['status']=='success' and not row['human_modified']
        row.update(included_numerator=bool(n),included_denominator=bool(d))
    return dict(metric=bundle['metrics'][metric],totals=bundle['totals'],rows=rows,calculation_version=CALCULATION_VERSION)
