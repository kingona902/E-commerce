# Backend integration contract V2

All routes prefix `/api/v1`. JSON success `{data: ..., meta:{run_id,data_revision,demo:true}}`; failure `{error:{code,message,request_id},meta:{...}}`. GET requires login except `/health`, `/demo`, `/auth/session`. Every POST except login requires cookie + `X-CSRF-Token` + `X-Run-Id` + `Idempotency-Key` (fresh UUID per logical command; retry same key/body). Same key/different body =409. Stale run/version =409. Unknown fields including actor/approver rejected (422). Money integer cents. Session cookies HttpOnly SameSite=strict. Login with `DEMO_ACCESS_CODE`, local default `demo-2026`; use same-origin fetch credentials. Local-only demo, not enterprise auth.

## Session/demo
- GET `/health`: `{status:"ok",schema_version:"2.0"}`
- GET `/demo`: `{run_id,campaign_id:"campaign-demo-01",seed_version:"v2.0",demo_clock:"2026-12-08",mode:"template",remote_available:boolean,simulated:true}`
- POST `/auth/login` `{code:string}` -> `{csrf_token,actor_id}` + cookie. Only route exempt write headers.
- GET `/auth/session` -> `{authenticated:boolean,csrf_token?:string,actor_id?:string}`.
- POST `/auth/logout` `{}` -> `{logged_out:true}`.
- POST `/demo/reset` `{confirmation:"RESET",expected_run_id:string}` -> demo object/new meta run.

## Product/content
- GET `/products/current` -> Product; GET `/products/versions` -> Product[].
- POST `/products/versions` `{expected_version:int,name:string,specification:string,moq:int,quote_policy:string,usage:string}` -> Product.
Product `{id,version,name,specification,moq,quote_policy,usage,facts:[{fact_id,display,source,status}],run_id}`.
- POST `/contents` `{product_version_id:string,brief:{target_customer:string,channel:"douyin"|"xiaohongshu",goal:string,format:"video"|"article"},provider_mode?:"template"|"remote"}` -> Content.
- GET `/contents` -> latest Content[]; GET `/contents/{id}` -> latest Content with `versions:Content[]`.
- POST `/contents/{id}/versions` `{expected_version:int,blocks:Block[]}` -> new Content.
- POST `/contents/{id}/checks` `{content_version_id:string}` -> Review.
- POST `/contents/{id}/approval` `{review_id:string,comment?:string}` -> Review approved.
- GET `/contents/{id}/export` -> `{markdown:string}`.
Block `{type:"copy"|"fact_ref"|"review_text",text?:string,fact_id?:string}`.
Content `{id,content_id,version,product_version_id,brief,blocks,rendered_text,provider_meta:{provider_mode,model,prompt_version,latency_ms,fallback_reason},review:Review,status,run_id}`. `id` is version ID; route `{id}` accepts content_id or version ID. Review `{id,content_version_id,verdict:"PASS"|"REVIEW"|"BLOCK",findings:string[],approved:boolean,rule_version,...}`. Approval allowed PASS/REVIEW with operator review, BLOCK forbidden.
- POST `/publications` `{content_version_id,review_id,channel,simulate_unknown?:boolean}` -> Publication.
- GET `/publications` -> Publication[]; GET `/publications/{id}` -> Publication.
- POST `/publications/{id}/reconcile` `{}` -> Publication.
Publication `{id,content_version_id,review_id,channel,status:"SIMULATED_SUCCESS"|"UNKNOWN",simulated:true,receipt,run_id}`. Unique version/channel independent of idempotency key.

## CRM
- POST `/conversations` `{publication_id:string}` -> Conversation.
- GET `/conversations` -> Conversation[]; GET `/conversations/{id}` -> Conversation.
Conversation `{id,publication_id,lead_id:null|string,state:"BOT"|"WAITING_HUMAN"|"HUMAN",version,messages:Message[],summary,run_id}`.
Message `{id,role:"customer"|"assistant"|"human",text,source_fact_ids:string[],provider_mode,created_at}`. Assistant messages additionally have `product_version_id`, `source_facts:[{fact_id,display,source,status}]`, `provider_meta:{provider_mode,model,prompt_version,latency_ms,fallback_reason}`. Conversation adds `provider_meta`, `summary_message_ids:string[]`, and `summary_provider_meta` with same metadata shape. These optional fields are absent on untouched historical seed messages.
- POST `/conversations/{id}/messages` `{client_message_id:string,text:string,role?:"customer"|"human",provider_mode?:"template"|"remote"}` -> Conversation. Default template; human reply requires HUMAN state. Remote generation is outside transaction; concurrent handoff discards generated reply but stores customer message and fallback_reason=conversation_changed; stale run returns409. Same client_message_id/text returns original conversation without duplicate model call. Different content same message ID returns409.
- POST `/conversations/{id}/handoff` `{action:"takeover"|"resume"|"request",expected_version:int}` -> Conversation.
- POST `/conversations/{id}/capture` `{contact_key:string,consent:boolean,summary:string,contact_verified:boolean,identity_name?:string}` -> `{lead:Lead,touch:object,deduplicated:boolean}`. Consent and verified contact required; identity conflict=409.
- GET `/leads` -> Lead[]; GET `/leads/{id}` -> Lead with touches/deals/followups/conversations.
Lead `{id,contact_key,identity_name,summary,contact_verified,need_present,in_scope,qualification:"valid"|"pending"|"invalid",consent,publication_id,version,run_id}`.
- POST `/leads/{id}/qualification` `{expected_version:int,valid:boolean,contact_verified:boolean,need_present:boolean,in_scope:boolean,reason:string}` -> Lead. Valid requires all three true. Creates unique first followup if consent.
- POST `/leads/{id}/consent` `{consent:boolean,expected_version:int}` -> Lead. Withdrawal cancels pending followups.
- GET `/followups` -> Followup[] `{id,lead_id,kind,state:"pending"|"completed"|"cancelled",note,version,run_id}`.
- POST `/followups/{id}/complete` `{expected_version:int,note:string}` -> Followup.
- POST `/leads/{id}/deals` `{amount_cents:int,signed_at:"2026-12-08",note?:string}` -> Deal `{id,lead_id,amount_cents,signed_at,status:"active"|"void",simulated:true,run_id}`.
- GET `/deals` -> Deal[]; POST `/deals/{id}/void` `{reason:string}` -> Deal.

## Analytics and Power BI
- GET `/analytics` -> `{calculation_version,totals,funnel:[{stage,label,value}],channels:[{channel,total,effective,deal_customers,signed_cents}],tasks:[{kind,status,count}],pending:{human_todos,unfollowed_effective,human_todo_ids:string[],unfollowed_lead_ids:string[]}}`.
  - `totals` exactly same calculation as `/metrics`.
  - Funnel stages in order `total/effective/followed/deal`. Followed = distinct currently-valid leads with a completed followup. Deal = distinct valid leads with active deals; historical seed deal can exist without completed followup, so do not imply stages always monotonically decrease.
  - Channel attribution is first captured lead publication's channel; missing source is `unknown`. No fabricated impressions, trends or allocated channel costs. Signed cents exclude void deals. Tasks groups all task records (including manual nodes) by kind/status. Unfollowed = valid leads without completed followup, including cancelled/no-consent leads; this is not authorization to contact them.
- GET `/exports/powerbi` -> `{tables:{leads:object[],publications:object[],conversations:object[],followups:object[],deals:object[],expenses:object[],tasks:object[],campaigns:object[]},export_meta:{schema_version:"2.0",calculation_version:"v2.0",run_id,campaign_id,generated_at,currency:"CNY",money_unit:"cents",demo:true,simulated:true}}`. All rows carry `run_id,campaign_id`; amount fields integer cents. All current-run rows including void deals are retained. To reconcile signed amounts and signed customer counts with `/analytics`, include only deals with `status=active` linked to leads with `qualification=valid`, and count distinct `lead_id` for customers. Tables are flat allowlisted projections; no operator/session/secret/model configuration. Conversations include summary but omit nested raw messages. Link publication IDs, lead IDs and campaign IDs; do not count joined child rows as lead totals. Frontend serializes CSV/ZIP and MUST escape CSV formula cells; backend returns JSON only. Both routes require authenticated session and use standard data/meta envelope.

## Metrics/audit
- GET `/metrics` -> `{calculation_version,totals:{T,E,D,C,S,G,A,N,human_nodes,raw_touches},metrics:{effective_rate,acquisition_cost,conversion_rate,achievement_rate,automation_rate}}`; each metric `{value:number|null,numerator,denominator,unit,explanation}`. Ratios 0..1; acquisition_cost value in cents.
- GET `/metrics/{metric}/details` -> `{metric,totals,rows:object[]}`; names above; same data_revision rules.
- GET `/audit` -> audit records[]; GET `/tasks` -> automation/manual task records[]. GET `/human-todos` -> human handoff tasks[]. Detail rows include `included_numerator` / `included_denominator` flags; e.g. void deals remain visible but excluded.

Consultation optionally uses remote LLM for constrained fact/question selection and extractive source-message summary, not free factual prose. High-risk/unknown questions bypass remote and transfer to human; metadata labels actual mode/fallback. See IMPLEMENTATION.md for operational limits and storage tradeoffs. Content `status=STALE` means product changed; historical approval remains recorded but cannot publish/export as APPROVED. User-supplied brief prose requires REVIEW. Capture cannot rebind a conversation to a different lead/contact (409); create a new conversation.

All arrays returned directly inside data, not `{items}`. No pagination (small demo). Synthetic seed IDs stable within run (`lead-01`..`lead-13`, `publication-seed`, etc.); new objects UUID-prefixed. `contact-demo-05` is existing pending lead for main demo. Seed T13/E4/D1/C120000/S200000/G1000000/A6/N10, raw touches15/human nodes3. Model optional environment `MODEL_API_BASE`, `MODEL_API_KEY`, `MODEL_NAME`; template mode always works offline. Static `web/dist` mounted by application after API routes.
