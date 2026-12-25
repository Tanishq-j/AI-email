# MAILEO — FULL-PROJECT RE-VERIFICATION AUDIT REPORT

**Date:** 2026-12-04  
**Spec:** [maileo_spec_full_project_audit.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/new_plan/maileo_spec_full_project_audit.md)  
**Governing Rules:** [docs/AGENT_RULES.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/docs/AGENT_RULES.md)

---

## 1. Never run
- **`docker ps` / `docker stats` & live container tests:** Docker Desktop daemon was not running today (`open //./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified`).
- **T6 (`LLMGateway` forced-exhaustion with `llm_quota:*` keys):** Not run today because Redis on `localhost:6379` was down (Docker not running).
- **Real external provider sends (T4 Gmail/Slack/Jira, Spec 02 OAuth, Spec 02b Twilio/Telegram/WebPush, Spec 06 deploy drills):** Not run; external OAuth/webhook/channel credentials or live sends were not executed.
- **Frontend build (`npm run build`):** Not run for [DemoSandbox.jsx](file:///c:/Users/123ta/Projects/AI-Email-Solution/frontend/src/components/DemoSandbox.jsx).

---

## 2. Sequencing Question (§1)
`maileo_step4r_and_step5_brief.md` **was not** executed in this conversation prior to starting Demo-Mode work, and **no standalone STOP R report with pasted raw R1–R10 output exists in `docs/`** (listed `docs/verification/` and `docs/reports/` — only `demo_mode_and_llm_gateway_status_report.md`, `spec_01_foundation_report.md`, `STATUS.md`, `test_traceability.md`, and `demo_and_gateway_implementation_report.md` exist).  
`scripts/run_step4r_scenarios.py` exists and `MASTER_HANDOFF.md` summarizes R1–R10 as signed off, and this conversation began from `MASTER_HANDOFF.md` with the operator signing off N1–N4 and requesting Demo-Mode. Therefore, **Spec 03 cannot be independently confirmed as Verified from repo artifacts alone without re-running `scripts/run_step4r_scenarios.py` against live containers.**

---

## 3. Spec-by-Spec Re-Verification (§2)

All `pytest` runs below were executed **today (2026-12-04)** against `NEON_DATABASE_URL`:

| Spec | Implementation Status (what exists, where) | Verification Status (today's raw output) | Discrepancy vs. `STATUS.md` |
| :--- | :--- | :--- | :--- |
| **01** | `backend/migrations/001_multi_tenancy_foundation.sql`, `backend/app/init_db.py` | **Implemented but unverified** (covered indirectly by `test_spec_01a` + `001` applied on Neon) | Matches `STATUS.md` |
| **01a** | `backend/migrations/002_identity_amendments.sql`, `backend/app/auth*` | **Verified** (unit/DB): `test_spec_01a_identity.py: exit=0 \| 15 passed, 8 warnings in 156.93s` | Matches `STATUS.md` |
| **02** | `backend/app/broker/`, `backend/app/dispatcher.py`, `backend/app/routers/connections.py` | **Implemented but unverified** (Redis down today): `test_spec_02_broker_and_n8n.py: exit=1 \| 1 failed, 8 passed`, `test_spec_02_connections_router.py: exit=1 \| 1 failed, 3 passed`, `dispatcher: 5 passed`, `ingestion: 3 passed`, `resolver: 4 passed`, `slots: 5 passed` | Matches `STATUS.md` |
| **02b** | `backend/migrations/009_notification_channels.sql`, `backend/app/notifications/` | **Implemented but unverified** (live Twilio/Telegram/Push not run): `test_spec_02b_notifications.py: exit=0 \| 9 passed, 7 warnings in 37.30s` | Matches `STATUS.md` |
| **02V** | `backend/tests/test_spec_02v_verification.py` | **Implemented but unverified** (Part D blocked on external creds): `test_spec_02v_verification.py: exit=0 \| 7 passed, 8 warnings in 119.88s` | Matches `STATUS.md` |
| **03** | `backend/app/queue/` (`celery_app.py`, `tasks/*.py`) | **Implemented but unverified** today (live containers not running, `test_14` failed): `test_spec_03_queue.py: exit=1 \| 1 failed, 15 passed, 1 warning in 83.33s` | **Discrepancy:** `STATUS.md` marks Spec 03 **Verified**, but no raw R1–R10 log is saved in `docs/` and `test_14` fails against `.env` (`STUCK_DISPATCH_MINUTES=10`) |
| **03b** | `backend/migrations/005_llm_reliability_and_usage.sql`, `backend/app/ai/` | **Implemented but unverified** (offline tests pass; live Groq/Gemini gate pending): `test_spec_03b_llm_reliability.py: exit=0 \| 11 passed, 7 warnings in 33.74s` | Matches `STATUS.md` |
| **03V** | Live verification steps | **Not implemented / In Progress** (containers down today) | Matches `STATUS.md` |
| **04** | `backend/migrations/006_context_store_and_retrieval.sql`, `010_pgvector_fastembed_384.sql`, `backend/app/context/` | **Implemented but unverified** (unit/DB tests pass; Step 5/7 pending): `test_spec_04_context.py: exit=0 \| 9 passed, 7 warnings in 82.18s` | Matches `STATUS.md` |
| **05** | `backend/migrations/007_hardening_security_and_rls.sql`, `backend/app/routes_policy.py` | **Implemented but unverified**: `test_spec_05_hardening.py: exit=1 \| 2 failed, 16 passed, 7 warnings in 61.67s` (`test_rls_maileo_app_*` hardcode `localhost:5432`) | Matches `STATUS.md` |
| **05V** | Specs 04/05 live verification | **In Progress** (`test_rls_maileo_app_*` failed on `localhost:5432`) | Matches `STATUS.md` |
| **06** | `deploy/`, `docker-compose.yml`, `backend/tests/test_spec_06_deployment.py` | **Implemented but unverified** (ops drills pending): `test_spec_06_deployment.py: exit=0 \| 6 passed, 7 warnings in 28.15s` | Matches `STATUS.md` |
| **06V** | Master Verification Plan | **In Progress** | Matches `STATUS.md` |
| **07** | `backend/app/dispatch/executor.py` (`DirectExecutor`) | **Implemented but unverified**: `test_spec_07_executor.py: exit=0 \| 13 passed, 1 warning in 4.17s` | Matches `STATUS.md` |
| **Demo & Gateway** | `011_demo_mode_and_llm_gateway.sql`, `012_demo_impl_detail.sql`, `backend/app/demo_routes.py`, `backend/app/ai/gateway.py`, `frontend/src/components/DemoSandbox.jsx` | **Implemented but unverified** (T2/T3 isolation verified today; T4 real dispatch interception & T6 Redis forced-exhaustion unverified) | **Discrepancy:** `STATUS.md` marked Demo **Verified**, which overstates T4 real dispatch, T6 Redis failover, and Neon `test_14` |

---

## 4. Specific Re-Checks (§3)

### T1 — Root-Cause of `test_14_worker_kill_sweeper_mark_unknown`
- **Not a Neon regression.** It is a pre-existing config mismatch between `.env` and `backend/tests/test_spec_03_queue.py`:
  - `.env` line 20 sets `STUCK_DISPATCH_MINUTES=10`.
  - `backend/app/queue/tasks/maintenance.py` line 24 reads `STUCK_DISPATCH_MINUTES = int(os.getenv("STUCK_DISPATCH_MINUTES", "5"))` (`10` at runtime).
  - `backend/tests/test_spec_03_queue.py` line 424 inserts `dispatched_at = now() - interval '6 minutes'`, assuming the default `5`.
  - Because `6 minutes < 10 minutes`, `sweep_stuck_work` does not match the row, leaving `status = 'dispatched'`.

### T2/T3 — Raw Session Tokens & Filtered SQL Rows
```
S1: {'session_id': '653e4d59-4d3f-4f15-8e03-ddcbf20e362d', 'session_token': 'aCx9o4aCIcC8OfxNZDWpsLhw-Rz6dvnk', 'expires_at': '2026-12-04T14:55:16.748814+00:00'}
S2: {'session_id': '82921ed1-c9f8-4897-a7ec-fc5d97bd1f2f', 'session_token': 'bHHYbvfqYMpgneFKmea_ol2Tksbh-9BI', 'expires_at': '2026-12-04T14:55:19.626335+00:00'}
IN1: {'item_id': 'demo-88b529690f27589d', 'demo_session_id': '653e4d59-4d3f-4f15-8e03-ddcbf20e362d', 'queued': False}
IN2: {'item_id': 'demo-0d85abc67a4b7d1e', 'demo_session_id': '82921ed1-c9f8-4897-a7ec-fc5d97bd1f2f', 'queued': False}
SQL S1 rows: [('demo-88b529690f27589d', 'queued', '653e4d59-4d3f-4f15-8e03-ddcbf20e362d')]
SQL S2 rows: [('demo-0d85abc67a4b7d1e', 'queued', '82921ed1-c9f8-4897-a7ec-fc5d97bd1f2f')]
```
*(Note: `queued: False` because Celery/Redis was not running today, so `process_email.delay` fell back.)*

### T4 — Real Dispatch Path vs. Demo Outbound Endpoint
Raw output from `POST /api/v1/demo/outbound`:
```
T4 bad: {'id': 'e761fc7e-8f41-4aac-bb95-08f8f06e86a2', 'status': 'redirected', 'requested_target': 'stranger@example.com', 'effective_target': 'tcjexample@gmail.com'}
T4 good: {'id': '79aa7866-8d90-40b5-ad52-e43f374f002b', 'status': 'sent', 'requested_target': 'tcjexample@gmail.com', 'effective_target': 'tcjexample@gmail.com'}
```
**Gap:** This endpoint records `redirected`/`sent` in `demo_items`; `check_demo_outbound_allowlist` is **not** yet wired into `DirectExecutor` / `dispatch_action`, and no real Gmail API/SMTP send to `tcjexample@gmail.com` was executed. Status: **Implemented but unverified** for the real dispatch path.

### T6 — `LLMGateway` Forced-Exhaustion
**Never run today** (Redis on `localhost:6379` was down because Docker Desktop was not running). Status: **Implemented but unverified**.

### `DemoSandbox.jsx`
- **What it is:** A React component at [DemoSandbox.jsx](file:///c:/Users/123ta/Projects/AI-Email-Solution/frontend/src/components/DemoSandbox.jsx) mounted at `/demo` in [App.jsx](file:///c:/Users/123ta/Projects/AI-Email-Solution/frontend/src/App.jsx#L27) providing a session banner, simulated inbound form, outbound allowlist/approval test form, and session activity list.
- **Origin:** Built in direct response to the operator's `2026-12-03` request: *"Please create frontend UI as required and use these skills for it /design-taste-frontend /impeccable /hallmark please make the required frontend pages as per the design, color scheme and style currently present in the already existing homepage please."*
- **Gap:** It currently calls `/api/v1/demo/*` (the `demo_items` endpoints) rather than `/demo/*` (`ingested_messages` / `action_requests`), and `npm run build` has not been run.

---

## 5. n8n — Current Real State (§4)
**Partially removed.** n8n was removed from `deploy/docker-compose.prod.yml`, `.env*.example`, `admin_routes.py`, and `AdminConsole.jsx`, **but** the root `n8n/` directory still exists (`Test-Path n8n -> True`) and 34 files across `backend/`, `frontend/`, and `docs/` still reference `n8n`:
```
Count Name
----- ----
   31 backend\app\broker\token_broker.py
    2 backend\app\broker\__init__.py
    1 backend\app\context\retrieval.py
    1 backend\app\dispatch\classifiers.py
   14 backend\app\dispatch\dispatcher.py
   22 backend\app\dispatch\executor.py
    6 backend\app\dispatch\__init__.py
    2 backend\app\ingestion\service.py
   54 backend\app\n8n\client.py
    7 backend\app\n8n\templates.py
    9 backend\app\n8n\__init__.py
   10 backend\app\routers\connections.py
    1 backend\app\routers\monitor.py
    1 backend\app\scheduling\slots.py
   69 backend\app\cli.py
    6 backend\app\contract.py
   39 backend\app\credential_broker.py
   18 backend\app\dispatcher.py
    1 backend\app\idempotency.py
    1 backend\app\init_db.py
    3 backend\app\main.py
    1 frontend\src\components\Dashboard.jsx
    4 frontend\src\components\Drafts.jsx
    4 docs\migration\feature_parity.md
    3 docs\migration\n8n_workflow_inventory.md
   16 docs\migration\review_package.md
    1 docs\ops\architecture_overview.md
   12 docs\ops\executor_decision.md
   13 docs\ops\n8n_state_inventory.md
    4 docs\ops\sizing_decision.md
    3 docs\security\rls_matrix.md
   10 docs\setup\n8n_runtime.md
    5 docs\verification\STATUS.md
    7 docs\verification\test_traceability.md
```

---

## 6. Whole-System Resource Snapshot (§5)
```
failed to connect to the docker API at npipe:////./pipe/dockerDesktopLinuxEngine; check if the path is correct and if the daemon is running: open //./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified.
```
Docker Desktop was not running at audit time, so no live container memory/CPU snapshot could be captured.

---

## STOP AUDIT
Stopping here per `maileo_spec_full_project_audit.md`. No further implementation work will start until you review this audit.
