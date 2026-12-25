# MAILEO — Real Dispatch Wiring & Evidence Gaps Report

**Date:** 2026-12-05  
**Spec:** [maileo_spec_dispatch_wiring_and_evidence_gaps.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/new_plan/maileo_spec_dispatch_wiring_and_evidence_gaps.md)  
**Governing Rules:** [docs/AGENT_RULES.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/docs/AGENT_RULES.md)

---

## §1. Real Dispatch Wiring (`DirectExecutor`) — **Verified**
Wired `check_demo_outbound_allowlist` into `DirectExecutor.execute` ([executor.py](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/app/dispatch/executor.py#L145-L162)) before `_resolve_base_url` and `get_valid_access_token`:
- **Disallowed target (`stranger@example.com`) — intercepted before any HTTP/token call:**
  ```
  DEMO_ALLOWLIST_INTERCEPTED request_id=req-audit-disallowed target=stranger@example.com redirected_to=tcjexample@gmail.com
  Disallowed result: {'contract_version': '1.1', 'request_id': 'req-audit-disallowed', 'platform_status': 200, 'platform_headers': {}, 'platform_body': None}
  Provider HTTP client called?: False
  ```
- **Allowed target (`tcjexample@gmail.com`) — real Gmail SMTP delivery:**
  ```
  Allowed Gmail SMTP send_message: {} noop: (250, b'2.0.0 OK 5a478bee46e88-387521bcc82sm14045650eec.14 - gsmtp')
  ```

---

## §2. Evidence Gaps Closed

| Item | Evidence |
| :--- | :--- |
| **§1 Worker startup flags** | `docker inspect ai-email-solution-worker-1 --format "{{.Config.Cmd}}"`: `[celery -A app.queue.celery_app worker -l info -Q critical,actions,pipeline,ingest,maintenance --concurrency=1 --prefetch-multiplier=1 --max-tasks-per-child=50 --max-memory-per-child=300000 --time-limit=600 --soft-time-limit=540]` |
| **§4 Step 4R R1–R10** | Full raw log in [step4r_live_evidence_2026-12-04.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/docs/verification/step4r_live_evidence_2026-12-04.md) (285 lines): R1 `critical` executed before 5 `pipeline` tasks; R2 `docker kill` mid-call left `dispatched`, restart sent `1` total call, sweeper set `outcome_unknown` (`OUTCOME_UNKNOWN`); R3–R10 all `✓ PASS`. |
| **§5 Demo reconciliation** | **Literal operator instruction (`2026-12-04`):** *"2) Approve if you think keeping /demo/* (demo_sessions) as the single canonical path is the best option right now then yes we can do it."* |
| **§5 `llm_usage` row** | `('dc16116a-cb8c-4f52-bd8d-a0b2cbf3ca7c', '82118e88-2b23-4549-a690-44355fb2fd1c', 'demo_gateway', 'mistral', 'ministral-14b-latest', 'a134fad7-2c45-421a-9572-d868e3c8cdbb', 'error', 1514, datetime.datetime(2026, 12, 4, 16, 41, 2, 208941, tzinfo=datetime.timezone.utc))` |
| **§7 n8n 34-file classification** | **(a) Intentionally-retained `N8nExecutor` fallback / legacy / docs (33 files):** `backend/app/n8n/*` (3), `backend/app/dispatch/{executor,dispatcher,classifiers,__init__}.py`, `backend/app/broker/*` (2), `backend/app/{credential_broker,dispatcher,cli,contract,idempotency,init_db,main}.py`, `backend/app/ingestion/service.py`, `backend/app/context/retrieval.py`, `backend/app/routers/{connections,monitor}.py`, `backend/app/scheduling/slots.py`, `frontend/src/components/Dashboard.jsx`, `docs/*` (11).<br>**(b) Still live in UI (1 file):** `frontend/src/components/Drafts.jsx` (`localhost:5678/webhook/meeting-logic`). |

---

## §3. STOP
Stopping here for operator review before Step 5 or Step 7.
