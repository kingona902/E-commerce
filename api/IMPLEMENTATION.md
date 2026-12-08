# Backend implementation and operating notes

## Run

From repository root, after `.venv` and `requirements.lock.txt` installation:

```powershell
.\.venv\Scripts\python.exe -m uvicorn api.app.main:app --host 127.0.0.1 --port 8000 --workers 1
.\.venv\Scripts\python.exe -m pytest api/tests -q
```

From api directory, `python -m uvicorn app.main:app` also works. Default DB is `api/data/demo.sqlite3`; override `DATABASE_URL=sqlite:////app/data/demo.sqlite3` for Docker. Parent directory of overridden DB must exist. Static files are repository `web/dist` when present at process start; rebuild then restart to pick up a previously absent directory. Health `/health` or `/api/v1/health` actually opens a database session. OpenAPI JSON `/openapi.json`, no CDN Swagger page.

`DEMO_ACCESS_CODE` sets login access code; absent config defaults to **demo-2026**, accepted only for loopback clients. For Docker port forwarding explicitly set the environment variable and bind published host port to 127.0.0.1. Login returns CSRF token and HttpOnly SameSite=Strict cookie. Session lifetime 12h. This is local operator separation, NOT enterprise authentication or proof of a human actor. No login rate limiting; do not expose publicly.

## Actual model boundary

Content supports remote mode via MODEL_API_BASE (OpenAI-compatible base including /v1 if required), MODEL_API_KEY, MODEL_NAME. Endpoint cannot be supplied by API callers. One request, no retry, 7.5-second wall deadline, safe template fallback with reason; worker has no database/session authority and late results are discarded. Content generation runs outside DB transaction/event loop; run and current product are checked again before save. All remote free prose is REVIEW, never certified as fact. Key and error message contents are not returned.

**Consultation defaults to local template mode; optional message provider_mode=remote enables constrained LLM reply selection and extractive summary.** One remote call selects allowed fact IDs, allowed follow-up question IDs and original message IDs; it cannot return free factual prose or database commands. Server renders facts from the current version and extracts exact source messages as summary. This is deliberately not unrestricted conversational generation. Template summaries concatenate the last three source messages; remote summaries select up to six, retaining source IDs. Messages expose product_version_id, source_facts and provider_meta; conversation exposes summary_provider_meta. Remote calls occur outside DB transactions/event loop, share a 7.5-second total budget, and redact demo contact identifiers/phone-like strings. Run, conversation version/state and product version are rechecked before applying results. Takeover/product change discards generated reply and stores the customer message without bot speech; reset returns 409. Fallbacks are explicit and counted degraded, not successful LLM automation. Unknown questions, price under manual-quote policy, high-risk multi-intent and instruction-related strings route to human before remote call. WAITING_HUMAN/HUMAN receive messages without automatic answers; explicit resume required. No live provider verification was possible without endpoint/key. Mock structured selection, invalid output, takeover/reset races and output source snapshots are tested.

## Persistence design tradeoff

SQLAlchemy/SQLite store domain entities in a scoped `records` table with JSON body, UNIQUE(run_id,kind,key); sessions, idempotency requests and state use dedicated SQL tables. This is not the design document's full normalized per-entity table schema. FK PRAGMA/WAL/busy_timeout are enabled, but JSON cross-entity relationships and contact/version/channel uniqueness are checked at the service layer under a **single-process writer lock**, not SQL foreign keys/unique indexes. Run one Uvicorn worker only. No multi-process concurrency claim. Contact duplicates and first followup uniqueness use guarded commands. Audit is application append-only, not tamper-proof against DB administrators. Schema version 2.0 is checked; unsupported versions fail, not migrate silently.

Product/content versions append; checks append; approval attaches actor/time to the checked review row (approval itself is not a separate normalized event table, but audit appends). Publish verifies latest content/current product/rule version and exact blocks digest. REVIEW permits deliberate operator approval; BLOCK never does. Regular expressions and typed references are conservative aids, not legal/semantic assurance. Free text always REVIEW. Same lead/date/amount active deal is also deduplicated even under a fresh key; therefore recording two genuinely identical deals on one day is intentionally not supported by this demo.

All metrics compute from current-run entities; detail rows expose included_numerator/included_denominator. Costs/amounts integer cents; zero denominator null. Manual nodes separate. Seed tasks have genuine stored outcome rows but are synthetic historical examples. External publication/reconcile always simulated; UNKNOWN demonstrates local controlled unknown/reconciliation, not a real platform network integration.

## Test evidence

`api/test-results.txt` records actual most recent pytest output. Coverage includes baseline arithmetic, cookie/CSRF/actor rejection, content/product versions, rule negatives, approval/publish idempotency, capture conflicts/dedup/consent, handoff, signing/void, zero denominators, persisted restart/static serving, remote fallback and reset rejecting late generation. Not a full production penetration/load test; browser acceptance belongs to frontend integration. Windows Starlette/AnyIO produces one upstream deprecation warning.
