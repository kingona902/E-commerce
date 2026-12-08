# V2 Backend Implementation Plan

**Goal:** Implement the V2 local synthetic business loop without touching web or root documentation.
**Architecture:** FastAPI command routes; SQLAlchemy SQLite persisted records and append-only versions; one transaction per command, serialized local writes. Separate content, CRM, metrics, seed and security modules.
**Tech Stack:** host Python 3.13, FastAPI, SQLAlchemy 2, pytest/httpx.
**Spec:** docs/requirements.md and docs/technical-design.md.

## Global constraints
Only api/, requirements files and .venv; no commits. Integer cents; authenticated operator cookie, CSRF, run and idempotency checks. No claimed production security or true external effects.

## Actual architecture limitation
SQLAlchemy scoped JSON entities rather than normalized per-domain SQL tables. Relationship/contact/channel invariants are application-only under a single-process lock, not database FK enforcement. Single Uvicorn worker required. Approval evidence is protected by application commands/digest, not DB-administrator tamper resistance. See IMPLEMENTATION.md for exact limits and model boundary.

## Review focus
Stale run after reset; duplicate command with changed payload; editing approved content; identity conflicts; task cancellation versus completion.

## Tasks
- [x] Add test cases for seed arithmetic, auth, idempotency, reset, content revision, CRM conversion and void.
- [x] Implement api/app/db.py and demo.py; seed all underlying rows and schema metadata.
- [x] Implement api/app/security.py and main.py create_app; validate commands and mount static web/dist.
- [x] Implement api/app/content.py structured facts/checks/approval/publication and adapter.py bounded optional remote provider.
- [x] Implement api/app/crm.py and metrics.py with same-source aggregations and drilldowns.
- [x] Install pinned requirements in repository .venv using host Python3.13; run pytest and retain actual output.
- [x] Review diff; report precise limitations and API contract to parent.
