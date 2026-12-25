# MAILEO — DOCKER RE-VERIFICATION, ISS-004 ROOT-CAUSE CHECK & STATUS CLOSEOUT REPORT

**Date:** 2026-12-21  
**Branch:** `audit/full-2026-12-09`  
**Spec:** `new_plan/maileo_spec_docker_reverify_and_status_closeout.md`  
**Docker Confirmed:**
```text
NAMES                         STATUS
ai-email-solution-beat-1      Up 9 minutes
ai-email-solution-backend-1   Up 9 minutes
ai-email-solution-worker-1    Up 9 minutes
ai-email-solution-redis-1     Up 9 minutes
ai-email-solution-db-1        Up 9 minutes
```

---

## Part A — Docker-Dependent Re-Verification

### A1. Scratch Postgres 18 (`maileo_scratch_pg18`) — From-Scratch Migration Test
- **Pass 1 (fresh DB, `init_db.create_tables` + `001`–`014`):**
```text
=== INIT_DB ===
Successfully created tables in postgresql://user:password@127.0.0.1:5439/email_intelligence
MIGRATIONS_FOUND: ['001_multi_tenancy_foundation.sql', '002_identity_amendments.sql', '002_provisioned_workflows.sql', '003_connections_and_actions.sql', '004_async_job_queue.sql', '005_llm_reliability_and_usage.sql', '006_context_store_and_retrieval.sql', '007_hardening_security_and_rls.sql', '008_google_consent_ledger.sql', '009_notification_channels.sql', '010_pgvector_fastembed_384.sql', '011_demo_mode_and_llm_gateway.sql', '012_demo_impl_detail.sql', '013_cleanup_unused_demo_tables.sql', '014_demo_rls_and_grants.sql']

=== PASS 1 ===
PASS 1 OK: 001_multi_tenancy_foundation.sql
PASS 1 OK: 002_identity_amendments.sql
PASS 1 OK: 002_provisioned_workflows.sql
PASS 1 OK: 003_connections_and_actions.sql
PASS 1 OK: 004_async_job_queue.sql
PASS 1 OK: 005_llm_reliability_and_usage.sql
PASS 1 OK: 006_context_store_and_retrieval.sql
PASS 1 OK: 007_hardening_security_and_rls.sql
PASS 1 OK: 008_google_consent_ledger.sql
PASS 1 OK: 009_notification_channels.sql
PASS 1 OK: 010_pgvector_fastembed_384.sql
PASS 1 OK: 011_demo_mode_and_llm_gateway.sql
PASS 1 OK: 012_demo_impl_detail.sql
PASS 1 OK: 013_cleanup_unused_demo_tables.sql
PASS 1 OK: 014_demo_rls_and_grants.sql
```
- **Pass 2 (initial run caught a second unguarded index on `platform`):**
```text
PASS 2 FAIL: 002_provisioned_workflows.sql -> UndefinedColumn: column "platform" does not exist
```
- **Fix applied:** Guarded `idx_provisioned_workflows_platform` with `IF EXISTS (... column_name = 'platform')` in `backend/migrations/002_provisioned_workflows.sql`.
- **Pass 2 (re-run after fix):**
```text
=== PASS 2 (after platform guard) ===
PASS 2 OK: 001_multi_tenancy_foundation.sql
PASS 2 OK: 002_identity_amendments.sql
PASS 2 OK: 002_provisioned_workflows.sql
PASS 2 OK: 003_connections_and_actions.sql
PASS 2 OK: 004_async_job_queue.sql
PASS 2 OK: 005_llm_reliability_and_usage.sql
PASS 2 OK: 006_context_store_and_retrieval.sql
PASS 2 OK: 007_hardening_security_and_rls.sql
PASS 2 OK: 008_google_consent_ledger.sql
PASS 2 OK: 009_notification_channels.sql
PASS 2 OK: 010_pgvector_fastembed_384.sql
PASS 2 OK: 011_demo_mode_and_llm_gateway.sql
PASS 2 OK: 012_demo_impl_detail.sql
PASS 2 OK: 013_cleanup_unused_demo_tables.sql
PASS 2 OK: 014_demo_rls_and_grants.sql
```
Scratch container `maileo_scratch_pg18` was removed immediately afterward. **`ISS-003` and `ISS-004` are now Verified.**

### A2. `ISS-011` — Slack HMAC fail-closed live re-test
```text
A2_PROD_UNSET: 503 {"detail":"Slack webhook signing secret not configured"}
A2_INVALID_SIG: 401 A2_VALID_SIG: 200 {'challenge': 'abc123'}
```
**Verified.**

### A3. `demo_sessions` / `demo_outbound_allowlist` cross-tenant RLS test (local `db-1`)
```text
A3_APPLIED_014_LOCAL: OK
A3_DEMO_SESSIONS_RLS: SELECT=0 | UPDATE=0 | DELETE=0 | INSERT_WRONG_ORG_DENIED=True
A3_DEMO_ALLOWLIST_RLS: SELECT_ROWS=0 | INSERT_DENIED=True
```
- **Intent confirmation for `demo_allowlist_read` (`FOR SELECT USING (true)`):** This is intentional and correct. `demo_outbound_allowlist` is a shared, non-tenant global list of safe demo target addresses/channels/projects (no `organization_id` column). `maileo_app` receives `SELECT`-only access (`INSERT_DENIED=True`), while writes are restricted to `maileo_system`/owner.

### A4. `ISS-002` — Dev Postgres image upgrade status
```text
PostgreSQL 15.4 (Debian 15.4-2.pgdg120+1) on x86_64-pc-linux-gnu, compiled by gcc (Debian 12.2.0-14) 12.2.0, 64-bit
SERVICE   IMAGE                       STATE
db        ankane/pgvector:v0.5.1      running
```
**Partial (not recreated in-place):** `docker-compose.yml` is updated to `pgvector/pgvector:pg18` and `pgvector/pgvector:pg18` is confirmed working (`A1`). However, the existing running `db-1` container uses a **PostgreSQL 15.4** data volume (`postgres_data`), which cannot be mounted directly into a PG 18 container without a `pg_dump`/`pg_restore` migration (recreating `db-1` blindly would crash-loop or risk losing local data).

### A5. `ISS-006` — `backend/requirements.txt` pinned from container `pip freeze`
```text
PINNED_COUNT: 22
fastapi==0.165.0
uvicorn==0.55.0
langchain==1.5.2
langgraph==1.2.25
langchain-groq==1.2.1
psycopg2-binary==2.9.13
sqlalchemy==2.1.9
pandas==3.1.2
python-dotenv==1.2.4
redis==8.2.0
requests==2.34.2
pyjwt==2.15.1
cryptography==50.0.2
celery==5.7.0
httpx==0.29.0
python-multipart==0.0.34
fastembed==0.9.1
pypdf==7.2.0
python-docx==1.2.0
pytest==9.2.0
apscheduler==3.11.3
psutil==7.2.2
```

### A6. `ISS-012` — Static analysis baseline (dedicated venv `C:\Users\123ta\maileo_audit_venv`)
- **`ruff check backend/app --statistics`:** `Found 1149 errors. [*] 748 fixable with --fix`. Top rules: `B008` (66), `UP034` (42), `S110` (31), `UP017` (22), `F821` (15 undefined-name), `RUF059` (15).
- **`mypy backend/app/dispatch backend/app/ai backend/app/queue backend/app/broker --ignore-missing-imports`:** `Found 12 errors in 4 files (checked 29 source files)`:
  - `backend\app\broker\token_broker.py`: 8 `None` checks on dict (`union-attr` / `index`)
  - `backend\app\queue\signals.py:16`: untyped `_task_start_times`
  - `backend\app\queue\tasks\context_tasks.py:171,191`: `Name "uuid" is not defined`
  - `backend\app\dispatch\dispatcher.py:343`: `Name "ensure_n8n_credential_synced" is not defined` (stale leftover from `N8nExecutor` removal — flagged for follow-up!)
- **`bandit -r backend/app -q -f txt`:** `Total lines of code: 13638 | Low: 45 | Medium: 5 | High: 0`
- **`vulture backend/app --min-confidence 80`:** 13 unused imports/variables (incl. `n8n_client` in `token_broker.py:298`, `call_llm_gateway` in `demo_routes.py:12`).
- **`pip-audit -r backend/requirements.txt`:** `No known vulnerabilities found`

### A7. `ISS-014` — `npm audit --omit=dev` & `axios` upgrade
- Initial audit flagged `axios 1.0.0 - 1.19.0` (9 total vulnerabilities: 1 moderate, 7 high, 1 critical). Latest available `axios`: **`1.22.0`**.
- Upgraded via `npm install axios@1.22.0` (outside vulnerable range).
- Re-run `npm audit --omit=dev`: **`6 vulnerabilities (5 high, 1 critical)`** (`vite`, `react-router`, etc.; **`axios` resolved**).

### A8. Container test re-runs (`ISS-016`, `ISS-018`, `ISS-020`, `ISS-025`)
```text
A8_ISS_016_BAD_UUID: 422 {"detail":[{"type":"uuid_parsing","loc":["path","alert_id"],"msg":"Input should be a valid UUID, invalid character: found `n` at 0","input":"not-a-uuid","ctx":{
A8_ISS_018_DELETE_MISSING: 404 {"detail":"Draft not found"}
A8_ISS_020_DEMO_SESSION_15: [200, 200, 200, 200, 200, 200, 200, 200, 200, 200, 429, 429, 429, 429, 429]
A8_ISS_025_OVERSIZED_55K: 413 {"detail":"Payload too large (max 50000 chars)"}
```
**All 4 verified.**

---

## Part B — `ISS-004` Root-Cause Answer

**Outcome (a) is true:** `provisioned_workflows.action_type` (and `platform`) are genuinely unused leftovers from the pre-n8n-removal Spec 01 §3.4a Pattern B design. `003_connections_and_actions.sql` omitting them is correct, and guarding the indexes in `002_provisioned_workflows.sql` is the right permanent fix.

**Grep evidence:**
- `action_type` appears **only** in the dead legacy n8n `backend/app/dispatcher.py:242-245` (`WHERE organization_id = %s AND action_type = %s AND platform = %s AND status = 'active'`).
- All active code (`app/routers/connections.py`, `app/retention/service.py`, `app/cli.py`, `tests/test_spec_02_dispatcher.py`, `tests/test_spec_03_queue.py`) queries `provisioned_workflows` using the Spec 02 schema (`capability`, `connection_id`, `n8n_workflow_id`, `webhook_path`), never `action_type`.

---

## Part C — External Gmail Test Objects (`1a25b0e475dc0a43`, `1a25b0f5ba0f250c`)

**Status: Blocked on Google OAuth reconnect (NOT deleted yet).**  
Both `tcjexample@gmail.com` connections in `db-1` are currently in `needs_reconnect` (Google testing-mode refresh token expired):
```text
GOOGLE_ROWS: [('38ffe008-bedf-4e79-9d4b-7588807ecb54', 'e076edea-b453-4bf8-bcea-2e2ebd92f049', 'needs_reconnect', 'tcjexample@gmail.com'), ('94257f06-3ebd-43ed-92b5-0b8f6b94003b', '468284f2-0095-45bc-bfb1-df993a7db814', 'needs_reconnect', 'tcjexample@gmail.com')]
```
Because no valid Google token exists in `db-1`, the Gmail API trash call could not be executed for `tcjexample@gmail.com`. `external_objects_ledger.md` was **not** falsely marked deleted. Once you reconnect Google OAuth (or trash them manually in Gmail), we can mark them deleted.

---

## Part D — Full Verbatim Content of `docs/verification/STATUS.md`

````markdown
# MAILEO VERIFICATION STATUS & SPEC LEDGER

**Last Updated:** 2026-12-21  
**Current Branch:** `audit/full-2026-12-09`  
**Architecture State:** `DirectExecutor` (`EXECUTOR_BACKEND=direct`) is the sole executor. `backend/app/n8n/`, `N8nExecutor`, `N8nClient`, `ensure_n8n_credential_synced`, `backend/app/idempotency.py`, `backend/app/seed_dashboard.py`, `frontend/src/components/CommandCenter.jsx`, and legacy `/api/v1/demo/*` (`demo_items`) handlers have been removed. Migrations `013` and `014` are applied on both remote Neon (`37` public tables) and local `db-1`.

---

## 1. Settled Operator Decisions & Closed Items

| Item | Status | Summary |
| :--- | :--- | :--- |
| **CI-8 (`N8nExecutor` removal)** | **Closed** | Operator approved removing all 4 cleanup classes (`2026-12-16T16:45:06+05:30`). All `app/n8n/` code and `N8nExecutor` paths removed; `DirectExecutor` is the sole executor. |
| **STOP G (Gemini paid-terms gate)** | **Closed by operator decision** | Gemini remains free-tier/unconfirmed permanently (`GEMINI_PAID_TERMS_CONFIRMED` stays unset/false). |
| **ISS-005 (Leaked Groq key)** | **Mitigated** | Old key (`last4=yQf5` from `b77df04f3bf3`) verified live against Groq API -> `401 invalid_api_key`. Key string remains in 3 commits (`0bc659c3bbc2`, `222f3f26d939`, `b77df04f3bf3`); git history scrub is optional and operator-gated. |
| **CI-1 (Dispatch-ID discrepancy)** | **Closed** | Resolved in `phase_00.md` §0.7. |

---

## 2. Spec Status Matrix

| Spec | Title | Status | Notes |
| :--- | :--- | :--- | :--- |
| **01** | Foundation Architecture | **Verified (scratch PG18)** | `ISS-003` (`knowledge_base` in `init_db.py`) & `ISS-004` (`002_provisioned_workflows.sql` guards for `action_type` and `platform`, confirmed dead/unused) verified: Pass 1 `15/15 OK`, Pass 2 `15/15 OK` on `pgvector/pgvector:pg18`. |
| **01a** | Identity Amendments | **Verified** | `test_spec_01a_identity.py`: `15 passed` in `phase_03.md`. |
| **02** | Connections, Broker & Executors | **Verified (`DirectExecutor` only)** | `N8nExecutor` removed (CI-8 closed). Slack Test Alert fixed (`chat.postMessage`) and verified `200`. |
| **02b** | Notification Channels | Partially verified | `test_spec_02b_notifications.py`: `9 passed`; `ISS-016` verified (`422` on non-UUID). Telegram/Twilio live deferred (missing credentials). |
| **03** | Async Queue, Fairness & Dead Letters | **Verified** | Step 4R R1–R10 passed (`phase_08.md`); `test_spec_03_queue.py`: `16/16`. 30m soak deferred. |
| **03b** | LLM Reliability & Fallbacks | **Verified; STOP G closed** | Groq model `openai/gpt-oss-120b`; `json_object` & `redact_for_llm` bugs fixed. `STOP G` closed by operator decision. |
| **04** | Context Store & Retrieval | **Verified** | `Recall@5: 93.3%`, offline FastEmbed `OFFLINE_OK`. `ISS-011` Slack HMAC verified live: `503` (prod/unset), `401` (invalid sig), `200` (valid sig). |
| **05** | Hardening, Security & RLS | **Verified** | `014_demo_rls_and_grants.sql` applied on Neon & local `db-1`. Local `maileo_app` RLS matrix: `SELECT=0 | UPDATE=0 | DELETE=0 | INSERT_WRONG_ORG_DENIED=True`; `demo_allowlist_read` (`SELECT USING (true)`) confirmed intentional (shared read-only allowlist, `INSERT_DENIED=True`). `ISS-016` (`422`), `ISS-018` (`404`), `ISS-019` (Neon org delete OK), `ISS-020` (`429`), `ISS-025` (`413`) all verified. |
| **06** | Deployment & Operations | Partially verified | `backend/requirements.txt` pinned (`22/22`, `pip-audit`: `No known vulnerabilities found`); `.env.example` expanded (`ISS-027`). `docker-compose.yml` updated to `pgvector/pgvector:pg18`, but existing local `postgres_data` volume still runs PG 15.4 until migrated. |
| **07** | Executor Decision | **Closed** | `DirectExecutor` is the sole executor; `app/n8n/` removed (CI-8 closed). |
| **Demo** | Demo Mode & Allowlist | **Verified** | `013_cleanup_unused_demo_tables.sql` applied on Neon & local `db-1` (`demo_items` & `llm_call_log` dropped). |

---

## 3. Open / Deferred Items

| Item | Status | Reason / Next Action |
| :--- | :--- | :--- |
| **Part C (2 Gmail messages `1a25b0e475dc0a43`, `1a25b0f5ba0f250c`)** | **Blocked on OAuth reconnect** | Both `tcjexample@gmail.com` Google connections in `db-1` are `needs_reconnect` (testing-mode refresh token expired); reconnect Google OAuth or trash them in Gmail UI. |
| **ISS-002 (Local `db-1` data volume upgrade)** | **Partial** | `docker-compose.yml` updated to `pgvector/pgvector:pg18`, but existing `db-1` volume is PG 15.4 (`pg_dump`/`pg_restore` required before recreating `db-1`). |
| **ISS-012 / Static analysis baseline** | **Baseline captured** | `ruff` (1149, incl. 15 `F821`), `mypy` (12 errors, incl. stale `ensure_n8n_credential_synced` at `dispatch/dispatcher.py:343`), `bandit` (0 High, 5 Med, 45 Low), `vulture` (13 items), `pip-audit` (0 vulns). |
| **ISS-014 (Remaining npm vulns)** | **Partial** | `axios` upgraded to `1.22.0` (`--omit=dev` dropped 9 → 6); `vite`/`react-router` advisories remain. |
| **Part A2 (Git history scrub)** | Optional | Awaiting explicit operator go-ahead (`0bc659c3bbc2`, `222f3f26d939`, `b77df04f3bf3`). |
| **Telegram/Twilio live, 30m soak, `tc`/disk fault injection** | Deferred | Explicitly out of scope. |

---

## 4. Latest Verification Snapshot (2026-12-21)
- `pytest --tb=short -q` (in `ai-email-solution-backend-1`): **`131 passed, 2 skipped, 6 warnings in 45.81s`**
- `cd frontend; npm run build`: **`✓ built in 1.75s`**
- `cd frontend; npm run lint`: **`0 errors, 278 warnings`**
````

---

## Part E — Final Suite, Build & Honest Open List

- **Backend tests:** `docker exec -e GMAIL_API_BASE_URL= ai-email-solution-backend-1 pytest --tb=short -q` -> **`131 passed, 2 skipped, 6 warnings in 45.81s`**
- **Frontend build:** `cd frontend; npm run build` -> **`✓ built in 1.75s`**
- **Honestly still open / deferred:**
  1. **Part C Gmail messages** (`1a25b0e475dc0a43`, `1a25b0f5ba0f250c`): blocked on `tcjexample@gmail.com` `needs_reconnect` token expiry.
  2. **`mypy`/`ruff` findings surfaced by `A6`:** most notably stale `ensure_n8n_credential_synced` at `backend/app/dispatch/dispatcher.py:343` and missing `uuid` in `backend/app/queue/tasks/context_tasks.py:171,191`.
  3. **`ISS-002` local `db-1` PG15 -> PG18 volume migration** (needs `pg_dump`/`pg_restore`).
  4. **`ISS-014` remaining 6 npm vulnerabilities** (`vite`/`react-router`; `axios` is fixed at `1.22.0`).
  5. **Part A2** optional git history scrub, plus deferred Telegram/Twilio live tests, 30-min soak, and `tc`/disk fault injection.
