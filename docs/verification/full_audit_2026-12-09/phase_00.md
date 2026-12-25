# Phase 0 — Baseline, Safety, and Environment Reconciliation

**Date:** 2026-12-09  
**Branch:** `audit/full-2026-12-09` (tag `pre-audit-2026-12-09` at `01d6840814d0174bad23ca039f2130061f1ac658`)  
**Status:** Done

---

## 0.1 Repository Baseline
- Starting commit on `main`: `01d6840814d0174bad23ca039f2130061f1ac658`
- Working tree was dirty with all uncommitted Spec 01–07 + Demo work, plus `.env` and `deploy/.env.prod` untracked because no root `.gitignore` existed (`ISS-001`).
- Created branch `audit/full-2026-12-09` and tag `pre-audit-2026-12-09`.
- Added root `.gitignore` (commit `1392ad7`) blocking `.env`, `deploy/.env.prod`, `__pycache__/`, `.pytest_cache/`, `.fastembed_cache/`, `node_modules/`, `dist/`, `*.pyc`, `*.log`.

## 0.2 Database Backup & Restore Verification (Neon Postgres 18.7)
- Backup path (external to repo): `C:\Users\123ta\maileo_backups\neon_pre_audit_2026-12-09.sql`
- Command: `docker run --rm -v C:\Users\123ta\maileo_backups:/backups -e PGURL=<redacted> pgvector/pgvector:pg18 sh -c 'pg_dump "$PGURL" --no-owner --no-acl -f /backups/neon_pre_audit_2026-12-09.sql && ls -lh /backups/neon_pre_audit_2026-12-09.sql'`
- Output:
```text
EXIT: 0
-rw-r--r-- 1 root root 895K Dec  9 12:49 /backups/neon_pre_audit_2026-12-09.sql
```
- Restored into `maileo_scratch_pg18` (`scratch_restore`, `pgvector/pgvector:pg18`):
```text
RESTORE_EXIT: 0 ERROR_COUNT: 0
TABLE_COUNT_NEON=39 TABLE_COUNT_SCRATCH=39
MISMATCHES=0
```
- Side-by-side table counts: all 39 tables matched (`action_requests`: 11, `alerts`: 12, `audit_log`: 18, `channel_provider_state`: 5, `contact_methods`: 2, `context_chunks`: 10, `context_daily_counters`: 12, `context_documents`: 10, `context_sources`: 36, `credential_provisioning_log`: 8, `demo_items`: 2, `demo_outbound_allowlist`: 3, `demo_sessions`: 18, `draft_replies`: 26, `email_actions`: 12, `gmail_sync_state`: 4, `ingested_messages`: 11, `llm_call_log`: 13, `llm_usage`: 15, `organizations`: 96, `platform_connections`: 21, `provisioned_workflows`: 15, `refresh_tokens`: 2, `signup_requests`: 14, `task_failures`: 286, `user_context_settings`: 2, `user_profiles`: 19, `users`: 109; remaining 11 tables: 0).

## 0.3 Environment Variable Reconciliation
- Total env vars referenced in code (`backend/app`, `frontend/src`, `scripts`): `118`.
- **`.env` readiness (values redacted):**
  - `GOOGLE_OAUTH_CLIENT_ID`: `SET (len 73)`
  - `GOOGLE_OAUTH_CLIENT_SECRET`: `SET (len 35)`
  - `SLACK_CLIENT_ID`: `SET (len 29)`
  - `SLACK_CLIENT_SECRET`: `SET (len 32)`
  - `SLACK_SIGNING_SECRET`: `SET (len 32)`
  - `ATLASSIAN_CLIENT_ID`: `SET (len 32)`
  - `ATLASSIAN_CLIENT_SECRET`: `SET (len 76)`
  - `TELEGRAM_BOT_TOKEN`: `MISSING` (Blocked on operator for Phase 7.3)
  - `VAPID_PUBLIC_KEY` / `VAPID_PRIVATE_KEY`: `MISSING` (May be generated locally in Phase 7.2)
  - `TWILIO_ACCOUNT_SID` / `TWILIO_AUTH_TOKEN` / `TWILIO_FROM_NUMBER`: `MISSING` (Blocked on operator for Phase 7.4)
- **Fixes applied (commit `4f4027a`):**
  - Added `GOOGLE_OAUTH_CLIENT_ID` / `GOOGLE_OAUTH_CLIENT_SECRET` fallback in `backend/app/auth_routes.py`.
  - Swept `124` `os.getenv(NAME, default)` calls for empty-string gotchas; updated `38` files in `backend/app/` to `(os.getenv(NAME) or default)` and verified compilation with `py_compile`.
  - Added `env_file: [.env]` to `backend`, `worker`, and `beat` in `docker-compose.yml` (previously `GOOGLE_OAUTH_CLIENT_ID: False` inside `backend-1`; after recreate: `GOOGLE_OAUTH_CLIENT_ID: True SLACK_SIGNING_SECRET: True ATLASSIAN_CLIENT_ID: True`).

## 0.4 & 0.5 Operator Confirmations
- Operator confirmed on `2026-12-09`:
  - Root `.gitignore` approved.
  - `auth_routes.py` fallback to `GOOGLE_OAUTH_CLIENT_ID` / `GOOGLE_OAUTH_CLIENT_SECRET` approved.
  - Slack and Jira console prerequisites completed; `SLACK_SIGNING_SECRET` added to `.env`.
  - Dedicated throwaway test resources confirmed (`tcjexample@gmail.com`, `DEMO_SLACK_CHANNEL_ID`, `https://tcjexample.atlassian.net` / `DEMO_JIRA_PROJECT_KEY`).

## 0.6 Secret Hygiene Scan
- `GIT_HISTORY_ENV_FILES: ['backend/.env']` (historical).
- `SCANNING DOCS/`: `0` token-shaped hits.
- `SCANNING GIT HISTORY DIFFS`: `1` hit (`commit b77df04f3bf3 [groq] -> gsk_... (len 56)`), logged in `issues_register.md` (`ISS-005`).

## 0.7 Resolve CI-1 (Dispatch ID Discrepancy)
- Executed `scenario_r7` against `backend-1` + `worker-1` + stub `8088`:
```text
  [Step 3] Calling POST /execute-draft/52 (expecting HTTP 202)...
    HTTP response: status=202, body={"action_id":"475443a6-595d-4b29-bda8-ab1a2ccc3fc1","status":"queued"}
  [Step 4] Waiting for dispatch_action req=475443a6-595d-4b29-bda8-ab1a2ccc3fc1 on worker...
    DB action_requests: status='succeeded', external_ids={'gmail_thread_id': 'thread-e2e-r7', 'gmail_message_id': 'sent-msg-999'}
```
- DB query:
```text
                  id                  | capability |   action   |  status   | error_code |                               external_ids                               
--------------------------------------+------------+------------+-----------+------------+--------------------------------------------------------------------------
 475443a6-595d-4b29-bda8-ab1a2ccc3fc1 | gmail      | send_email | succeeded |            | {"gmail_thread_id": "thread-e2e-r7", "gmail_message_id": "sent-msg-999"}
(1 row)
```
- **Root cause of CI-1:** In `backend/app/main.py:510-520`, `/execute-draft/{draft_id}` returns `act_id = str(act_row["id"])` directly from `INSERT INTO action_requests ... RETURNING id` and passes `act_id` directly to `queue_dispatch_action.delay(act_id)`. In `backend/app/queue/tasks/actions.py:61`, `dispatch_action` queries `SELECT * FROM action_requests WHERE id = %s`. There is no derivation; they are the exact same UUID. The earlier mismatch in `finish_pipeline_evidence_report.md` was a transcription error in that report.

## 0.8 Stack Bring-Up & Tunnel Plan
- Dev stack (`db-1`, `redis-1`, `backend-1`, `worker-1`, `beat-1`) up and healthy; `GET /health/ready` → `{"status":"ok"}`.
- Temporary HTTPS tunnel for Slack/Jira webhooks will be opened at the start of Phase 5 and torn down at the end of Phase 6 so the dev stack is not exposed during Phases 1–4.

## 0.9 From-Scratch Migration Test (`scratch_mig` on `maileo_scratch_pg18`)
- `init_db.create_tables` succeeded (`0`), then:
```text
=== MIGRATION PASS 1 ===
  001_multi_tenancy_foundation.sql: FAIL(3) -> ERROR: relation "knowledge_base" does not exist
  002_identity_amendments.sql: OK
  002_provisioned_workflows.sql: OK
  003..006: OK
  007_hardening_security_and_rls.sql: FAIL(3) -> ERROR: relation "knowledge_base" does not exist
  008..012: OK

=== MIGRATION PASS 2 (Idempotence) ===
  001_multi_tenancy_foundation.sql: FAIL(3) -> ERROR: relation "knowledge_base" does not exist
  002_provisioned_workflows.sql: FAIL(3) -> ERROR: column "action_type" does not exist
  007_hardening_security_and_rls.sql: FAIL(3) -> ERROR: relation "knowledge_base" does not exist
```
- Logged as `ISS-003` (missing `knowledge_base` creation in `init_db.py`/`001`) and `ISS-004` (`002_provisioned_workflows.sql` non-idempotent).
