# Phase 18 — Gated Cleanup Execution

**Date:** 2026-12-16  
**Branch:** `audit/full-2026-12-09`  
**Operator Approval:** Explicit approval granted for Class 1, Class 2, Class 3, and Class 4 (`N8nExecutor` / `backend/app/n8n/`).

---

## Executed Removals & Refactors

### Class 1 — Untracked / Regenerable Artifacts
- Removed `requests.log` and `backend/requests.log` (if present).
- Removed temporary scratch container `maileo_scratch_pg18` (`docker rm -f maileo_scratch_pg18`).

### Class 2 — Unused / Superseded Files
- Deleted `frontend/src/components/CommandCenter.jsx` (`0` external references).
- Deleted `backend/app/seed_dashboard.py` (`0` references).
- Deleted `backend/app/idempotency.py` (queried non-existent `idempotency_records`) and removed its dead calls from `backend/app/dispatcher.py`.
- Removed unmounted legacy `router` (`/api/v1/demo/*` and `demo_items` handlers) from `backend/app/demo_routes.py`, preserving `spec_router` (`/demo/*`) and `OutboundRequest`.

### Class 3 — Unused Database Objects
- Created `backend/migrations/013_cleanup_unused_demo_tables.sql`:
  ```sql
  DROP TABLE IF EXISTS demo_items CASCADE;
  DROP TABLE IF EXISTS llm_call_log CASCADE;
  ```
- Applied migration `013` on `ai-email-solution-db-1` (`DROP TABLE`, `DROP TABLE`).

### Class 4 — `N8nExecutor` & `backend/app/n8n/`
- Deleted `backend/app/n8n/` (`client.py`, `templates.py`, `__init__.py`).
- Updated `backend/app/dispatch/executor.py`, `backend/app/dispatch/__init__.py`, `backend/app/dispatch/dispatcher.py`, `backend/app/broker/token_broker.py`, `backend/app/broker/__init__.py`, `backend/app/routers/connections.py`, and `backend/app/cli.py` to remove `N8nExecutor`, `N8nClient`, and `ensure_n8n_credential_synced`, keeping `DirectExecutor` and local `validate_api_path`/`validate_http_method` intact.
- Updated `backend/tests/test_spec_02_broker_and_n8n.py` (removed 3 n8n-only tests, kept 6 broker tests) and `backend/tests/test_spec_07_executor.py` (removed `N8nExecutor` and `cmd_n8n_cleanup_all` test).

---

## Post-Cleanup Verification
- `docker exec ai-email-solution-backend-1 python -c "import requests; print(requests.get('http://127.0.0.1:8000/health/ready').status_code)"` -> `200`
- `docker exec -e GMAIL_API_BASE_URL= ai-email-solution-backend-1 pytest --tb=short -q` -> **`131 passed, 2 skipped, 6 warnings in 41.96s`**
- `cd frontend; npm run build` -> **`✓ built in 2.73s`**
