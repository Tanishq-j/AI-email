# MAILEO — REMEDIATION PASS & POST-AUDIT CLOSEOUT REPORT

**Date:** 2026-12-21  
**Branch:** `audit/full-2026-12-09`  
**Spec:** `new_plan/maileo_spec_remediation_pass_and_closeout.md`  
**Environment Note:** Docker Desktop was stopped during this run (`npipe:////./pipe/dockerDesktopLinuxEngine` unavailable), so all remote Neon, host frontend, git, and code-edit items were executed and verified directly, while Docker-dependent verification steps (scratch PG18 Pass 1/Pass 2, local `db-1` apply, `pip freeze`, and Linux container `pytest`) are explicitly listed as pending Docker Desktop.

---

## Part A — Security Follow-Up (`ISS-005`)

### A1. Old Groq key verification (raw output)
Old key recovered in memory from `b77df04f3bf3` (`len=56, last4=yQf5`; full key never printed) and tested directly against `https://api.groq.com/openai/v1/models` with `httpx`:
```text
A1_HTTPX_STATUS: 401 BODY: {"error":{"message":"Invalid API Key","type":"invalid_request_error","code":"invalid_api_key"}}
```
**Result:** Confirmed invalidated (**`401 invalid_api_key`**).

### A2. Git history scan (no scrub executed)
Commits containing the old key (`last4=yQf5`) and branches containing them:
```text
0bc659c3bbc22dbed3895ced71eae837181a588d 2026-04-16 11:13:18 +0530 feat: implement database schema initialization, frontend shell navigation, and identity agent logic
222f3f26d939ddee6dd41256b65e0601df18ada4 2026-04-16 06:49:38 +0530 feat: implement planner agent node for Groq-based n8n automation command generation
b77df04f3bf3a49743c1a3456fbe94c1caaf9254 2026-04-15 17:42:42 +0530 feat: implement FastAPI gateway, LangGraph orchestration, and dashboard integration for email processing

All 3 commits are reachable on:
* audit/full-2026-12-09
  main
  remotes/origin/main
```
**Proposed mechanism (NOT executed):** `git filter-repo --replace-text` (or BFG Repo-Cleaner) to replace the key string across history, followed by `git push --force-with-lease`. Requires explicit operator go-ahead because it rewrites history and requires collaborators to re-clone.

---

## Part B — Migration Integrity (`ISS-003`, `ISS-004`)

### B1. `ISS-003` — `knowledge_base` creation
- Inspected live Neon `knowledge_base` schema:
  ```text
  KB_COLS: [('id', 'integer', 'NO', "nextval('knowledge_base_id_seq'::regclass)", 'int4'), ('title', 'text', 'YES', None, 'text'), ('content', 'text', 'YES', None, 'text'), ('category', 'text', 'YES', None, 'text'), ('created_at', 'timestamp with time zone', 'YES', 'now()', 'timestamptz'), ('organization_id', 'uuid', 'NO', None, 'uuid')]
  ```
- **Fix applied:** Added `CREATE TABLE IF NOT EXISTS knowledge_base (id SERIAL PRIMARY KEY, title TEXT, content TEXT, category TEXT, created_at TIMESTAMPTZ DEFAULT now());` to `backend/app/init_db.py` (lines 87–96), matching how `tasks`, `email_actions`, `draft_replies`, and `user_profiles` are created before `001` adds `organization_id`.

### B2. `ISS-004` — `002_provisioned_workflows.sql` idempotence
- Root cause: `003_connections_and_actions.sql:8` drops and recreates `provisioned_workflows` without column `action_type`; re-running `002_provisioned_workflows.sql` then failed on `CREATE INDEX ... (organization_id, action_type)`.
- **Fix applied:** Wrapped `idx_provisioned_workflows_org_action` creation in `DO $$ BEGIN IF EXISTS (... column_name = 'action_type') THEN ... END IF; END $$;` in `backend/migrations/002_provisioned_workflows.sql`.

### B3. Scratch Postgres 18 Pass 1 & Pass 2
**Status: Pending Docker Desktop.** Docker daemon was unavailable during this run, so `ISS-003` and `ISS-004` remain marked **Fixed in code / Pending scratch DB proof** (not marked fully verified until both passes run cleanly).

---

## Part C — Security Hardening & Remote Neon Reconciliation

### C1. `ISS-011` — Slack HMAC fail-closed in production
- **Fix applied:** Updated `backend/app/context/routes.py` (lines 453–467) so when `SLACK_SIGNING_SECRET` is empty/unset and `APP_ENV == "production"`, the endpoint raises `HTTPException(status_code=503, detail="Slack webhook signing secret not configured")`.
- **Verification status:** Test re-run pending Docker Desktop.

### C2. `ISS-015` — `014_demo_rls_and_grants.sql` (also includes `ISS-019`)
- Created `backend/migrations/014_demo_rls_and_grants.sql` adding:
  - `GRANT SELECT, INSERT, UPDATE, DELETE ON demo_sessions TO maileo_app` and `GRANT SELECT ON demo_outbound_allowlist TO maileo_app`
  - `ENABLE/FORCE ROW LEVEL SECURITY` + `tenant_isolation` policy (`USING` + `WITH CHECK` on `organization_id`) on `demo_sessions`
  - `ENABLE/FORCE ROW LEVEL SECURITY` + `demo_allowlist_read` (`FOR SELECT USING (true)`) on `demo_outbound_allowlist`
  - Drops `organization_id` FK on `audit_log` (`ISS-019`)
- **Applied & verified on remote Neon:**
  ```text
  APPLIED: backend/migrations/014_demo_rls_and_grants.sql
  NEON_DEMO_RLS_AFTER: [('demo_outbound_allowlist', True), ('demo_sessions', True)]
  NEON_DEMO_POLICIES_AFTER: [('demo_outbound_allowlist', 'demo_allowlist_read', 'SELECT', 'true', None), ('demo_sessions', 'tenant_isolation', 'ALL', "(organization_id = (NULLIF(current_setting('app.current_org_id'::text, true), ''::text))::uuid)", "(organization_id = (NULLIF(current_setting('app.current_org_id'::text, true), ''::text))::uuid)")]
  NEON_AUDIT_LOG_ORG_FK_AFTER: []
  NEON_DEMO_GRANTS: [('maileo_app', True, True, False), ('maileo_system', True, True, True)]
  ```
- **Caveat:** Running `SET LOCAL ROLE maileo_app` on Neon failed with `permission denied to set role "maileo_app"` (`neondb_owner` has `rolbypassrls=True`). Full `maileo_app` cross-tenant `SELECT=/UPDATE=/DELETE=/INSERT_WRONG_ORG_DENIED=` check should be re-run on local `db-1` once Docker Desktop is started.

### C3. Migration `013` applied on remote Neon
- **Fresh backup:**
  ```text
  FullName: C:\Users\123ta\maileo_backups\neon_pre_remediation_2026-12-21.sql
  Length:   975588 bytes
  Exit:     0
  ```
- **Applied & verified on remote Neon:**
  ```text
  APPLIED: backend/migrations/013_cleanup_unused_demo_tables.sql
  NEON_TABLES_AFTER_COUNT: 37
  HAS_demo_items: False
  HAS_llm_call_log: False
  ```

### C4. Neon migration reconciliation (`001`–`014`)
- `001`–`012`: All expected tables and `012` columns present on Neon.
- `013`: Applied on Neon (`demo_items` and `llm_call_log` dropped; `37` public tables remaining).
- `014`: Applied on Neon (`demo_outbound_allowlist.rowsecurity=True`, `demo_sessions.rowsecurity=True`, `audit_log` FK dropped).
- **Proposal:** Add a lightweight `schema_migrations (filename TEXT PRIMARY KEY, applied_at TIMESTAMPTZ DEFAULT now())` table in a future migration so reconciliation doesn't rely on table/column inspection.

---

## Part D — Lower-Priority Batch

| Issue | Status | Raw Evidence / Notes |
| :--- | :--- | :--- |
| **ISS-002** | Updated / Restart pending | `docker-compose.yml` updated from `ankane/pgvector:v0.5.1` to `pgvector/pgvector:pg18`; startup check awaiting Docker Desktop. |
| **ISS-006** | Pending Docker | Needs `pip freeze` from running Linux container. |
| **ISS-007** | **Fixed & Verified** | Replaced hardcoded `http://127.0.0.1:8000` in `App.jsx`, `ConnectionsPage.jsx`, `Dashboard.jsx`, `EscalationMonitor.jsx`, `NotificationSettings.jsx`, `PersonalSpace.jsx`, `DemoSandbox.jsx`, `Drafts.jsx` with `import.meta.env.VITE_API_BASE_URL || ...`. `npm run build` -> `✓ built in 2.58s`. |
| **ISS-008** | **Already Fixed** | `backend/app/routers/monitor.py:24` already reads `os.getenv("DATABASE_URL") or ...`; `seed_dashboard.py` was removed in Phase 18. |
| **ISS-012** | Deferred | `ruff`, `mypy`, `bandit`, `vulture`, `pip-audit` are not installed on host (`installed=False`). |
| **ISS-013** | **Fixed & Verified** | Added `frontend/eslint.config.js`. `npm run lint` -> **`✖ 278 problems (0 errors, 278 warnings)`**. |
| **ISS-014** | Blocked (network) | `npm audit --omit=dev` failed with `Client network socket disconnected before secure TLS connection was established`. |
| **ISS-016** | Fixed in code | `acknowledge_alert_endpoint` now type-annotates `alert_id: UUID` in `backend/app/routers/notifications.py`. Container test re-run pending Docker. |
| **ISS-018** | Fixed in code | `DELETE /drafts/{draft_id}` in `backend/app/main.py` now raises `HTTPException(404)` when `cursor.rowcount == 0` (and re-raises `HTTPException` before generic `except`). Container test re-run pending Docker. |
| **ISS-019** | **Fixed & Verified on Neon** | Dropped `organization_id` FK on `audit_log` in `014_demo_rls_and_grants.sql`. Live Neon rolled-back test: `ISS_019_ORG_DELETE_WITH_AUDIT_LOG: OK rowcount= 1`, `TRANSACTION_ROLLED_BACK_CLEANLY`. |
| **ISS-020** | Fixed in code | Added `demo_session` policy (`10/60s`) to `backend/app/ratelimit.py` and wired `check_rate_limit(f"demo_session:{client_ip}", "demo_session")` into `POST /demo/session` in `backend/app/demo_routes.py`. Container test re-run pending Docker. |
| **ISS-025** | Fixed in code | Added `MAX_DEMO_INBOUND_CHARS` (`50000`) check returning `413` to `POST /demo/{session_token}/simulate-inbound` in `backend/app/demo_routes.py`. Container test re-run pending Docker. |
| **ISS-027** | **Fixed** | Added missing placeholder vars (`APP_ENV`, `AUTO_LOGIN_DEMO_USER`, `NEON_DATABASE_URL`, `SYSTEM_DATABASE_URL`, `EXECUTOR_BACKEND`, `SECURITY_RATELIMIT_FAIL_CLOSED`, `LLM_*`, `GROQ_*`, `GEMINI_*`, `OPENROUTER_*`, `DEMO_*`, `MAX_DEMO_INBOUND_CHARS`, `EMBEDDER_BACKEND`, `CONTEXT_*`, `SLACK_SIGNING_SECRET`, `VAPID_*`, `TELEGRAM_*`, `TWILIO_*`, `*_RETENTION_DAYS`, `RETENTION_BATCH_SIZE`, `GMAIL_API_BASE_URL`, `GMAIL_POLL_BATCH_SIZE`, `JWT_SECRET_KEY`) to `.env.example`. |

---

## Part E — Pending External Objects (Operator Decision Required)

Two test Gmail messages remain untouched per spec (`external_objects_ledger.md`):
- `1a25b0e475dc0a43`
- `1a25b0f5ba0f250c`

**Question for operator:** Choose **(a) leave them as-is** in the dedicated demo account, or **(b) trash/delete them** via the Gmail API.

---

## Part F — Rebuilt `STATUS.md`

Full verbatim content of the rebuilt `docs/verification/STATUS.md` is saved at `docs/verification/STATUS.md` (not duplicated here to avoid drift — read `docs/verification/STATUS.md` directly).
