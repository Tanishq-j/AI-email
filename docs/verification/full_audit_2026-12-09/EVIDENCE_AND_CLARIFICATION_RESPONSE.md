# MAILEO — EVIDENCE & CLARIFICATION RESPONSE (Pre-Planning Gate)

**Generated:** 2026-12-21  
**Source Request:** `new_plan/maileo_evidence_and_clarification_request.md`  
**Mode:** Strictly read-only evidence compilation. No application code, secrets, or databases were modified to generate this document.

---

## Section B — The N8nExecutor deletion (CI-8)

### B1. Verbatim operator approval message on record
In this conversation, immediately prior to executing Phase 18 cleanup, the assistant asked the operator to confirm each class from `cleanup_inventory.md`, including:
> - **Class 4 (`N8nExecutor`):** Keep for one release per Spec 07 E3, or remove now?

The operator responded verbatim at **`2026-12-16T16:45:06+05:30`**:
> `I approve all 4 classes to be removed from the project, also go ahead and finish pahse 19 as well please.`

### B2. Log presence note
The message above exists verbatim in this conversation log (`2026-12-16T16:45:06+05:30`). The operator (Tanishq) may independently confirm whether that message was intended to override CI-8's one-release hold. Note also that the `provisioned_workflows` table itself was **not** dropped (only `backend/app/n8n/`, `N8nExecutor`, `N8nClient`, `ensure_n8n_credential_synced`, and the n8n CLI/test hooks were removed), and `EXECUTOR_BACKEND` env references remain as dead/ignored env vars in `docker-compose.yml` and `executor.py`.

---

## Section C — Security: leaked credential (`ISS-005`)

- **C1. Has the Groq key in commit `b77df04f3bf3` been rotated/revoked in the Groq console?**  
  **Unverified / No evidence on record.** No rotation confirmation, screenshot description, or new-key last-4 record exists in this session or in `docs/verification/full_audit_2026-12-09/`. (Note: on 2026-12-15, `backend/.env` was updated only to change `GROQ_MODEL` from `llama-3.3-70b-versatile` to `openai/gpt-oss-120b`; `GROQ_API_KEY` was not rotated.)
- **C2. Has the key been scrubbed from git history?**  
  **No.** Read-only check (`git branch -a --contains b77df04f3bf3`) returned:
  ```text
  * audit/full-2026-12-09
    main
    remotes/origin/main
  b77df04f3bf3a49743c1a3456fbe94c1caaf9254 2026-04-15 17:42:42 +0530 feat: implement FastAPI gateway, LangGraph orchestration, and dashboard integration for email processing
  ```
  `b77df04f3bf3` is still reachable on `audit/full-2026-12-09`, `main`, and `remotes/origin/main`.
- **C3. Status:**  
  **OPEN — Flagged plainly for immediate operator decision.** Neither C1 nor C2 has been completed. No silent fix was attempted.

---

## Section D — Carried-forward open issue not mentioned in `FINAL_REPORT.md`

### D1. CI-1 — Dispatch-ID discrepancy
**Status: (a) Resolved in `phase_00.md` (item 0.7), omitted from `FINAL_REPORT.md` and `issues_register.md`.**  
Raw unedited evidence from `phase_00.md` is included verbatim in **Section A1** below (`phase_00.md`, section `0.7`). It was not surfaced in `FINAL_REPORT.md`'s summary, which is why it appeared missing there.

---

## Section E — Other Open/High issues needing detail (no fixes implemented)

### E1. `ISS-003` — `init_db.py` and `knowledge_base`
- **What the issue is:** `backend/app/init_db.py` creates only 4 tables (`tasks`, `email_actions`, `draft_replies`, `user_profiles`) and does **not** create `knowledge_base`. However:
  - `backend/migrations/001_multi_tenancy_foundation.sql` (lines 68, 99, 105, 113) runs `ALTER TABLE knowledge_base ADD COLUMN IF NOT EXISTS organization_id ...`, `UPDATE knowledge_base ...`, `ALTER COLUMN organization_id SET NOT NULL`, and `CREATE INDEX ... ON knowledge_base`.
  - `backend/migrations/007_hardening_security_and_rls.sql` (lines 77, 105) enables RLS/grants on `knowledge_base`.
- **Risk if left as-is:** Running `init_db.py` + migrations `001`–`013` on a brand-new empty Postgres database fails on `001` (and `007`) because `knowledge_base` does not exist yet. Existing databases (Neon and local `db-1`) already have `knowledge_base`.
- **Proposed fix (not implemented):** Add `CREATE TABLE IF NOT EXISTS knowledge_base (...)` to `backend/app/init_db.py` (or guard the `ALTER`/`UPDATE` in `001` / create the table at the top of `001` before altering it) and re-test from-scratch migration on an empty Postgres 18 scratch DB.

### E2. `ISS-011` — Slack HMAC signature verification fails open
- **What the issue is:** In `backend/app/context/routes.py` lines 454–463:
  ```python
  signing_secret = os.getenv("SLACK_SIGNING_SECRET", "")
  if signing_secret:
      sig_base = f"v0:{slack_ts}:{raw_body.decode('utf-8', errors='replace')}"
      expected_sig = "v0=" + hmac.new(
          signing_secret.encode("utf-8"),
          sig_base.encode("utf-8"),
          hashlib.sha256
      ).hexdigest()
      if not hmac.compare_digest(slack_sig, expected_sig):
          raise HTTPException(status_code=401, detail="Invalid signature")
  ```
- **When it fails open:** Whenever `SLACK_SIGNING_SECRET` is empty or unset in the environment — **regardless of `APP_ENV`**. Under that condition, only the 5-minute timestamp check runs; any caller with a current `X-Slack-Request-Timestamp` header can bypass HMAC verification completely and send forged Slack events (e.g., `app_uninstalled`, `tokens_revoked`).
- **Proposed fix (not implemented):** If `not signing_secret`, fail closed (return HTTP `503` or `401`) when `APP_ENV=production` (or unconditionally, allowing an explicit opt-in test bypass only in unit tests).

### E3. `ISS-015` — `demo_sessions` (and `demo_outbound_allowlist`) RLS/grants gap in SQL migrations
- **What the issue is:**
  - `backend/migrations/011_demo_mode_and_llm_gateway.sql` creates `demo_sessions`, `demo_items`, and `llm_call_log` with **no** `ENABLE ROW LEVEL SECURITY`, **no** `FORCE ROW LEVEL SECURITY`, **no** RLS policies, and **no** `GRANT`s for `maileo_app` / `maileo_system`.
  - `backend/migrations/012_demo_impl_detail.sql` alters `demo_sessions` and creates `demo_outbound_allowlist` with **no** RLS or `GRANT` statements either.
  - Read-only check against remote Neon today returned:
    ```text
    NEON_DEMO_RLS: [('demo_outbound_allowlist', False), ('demo_sessions', True)]
    ```
    So `demo_sessions` has RLS enabled on Neon only because it was applied manually outside the SQL migration files, while `demo_outbound_allowlist` has RLS disabled (`False`) on Neon.
- **Risk if left as-is:** Any new/rebuilt database provisioned solely from SQL migrations will lack RLS and proper role grants on `demo_sessions` and `demo_outbound_allowlist`.
- **Proposed fix (not implemented):** Add a dedicated migration (e.g., `014_demo_rls_and_grants.sql`) capturing the exact `ENABLE/FORCE ROW LEVEL SECURITY`, policies, and `GRANT`s for `demo_sessions` and `demo_outbound_allowlist` so migrations match Neon.

---

## Section F — Migration 013 on remote Neon (read-only check performed 2026-12-21)

- **F1. Do `demo_items` and `llm_call_log` still exist on remote Neon?**  
  **Yes — both still exist on remote Neon.** Read-only query output (`NEON_DATABASE_URL` from `.env`):
  ```text
  NEON_TABLES_COUNT: 39
  HAS_demo_items: True
  HAS_llm_call_log: True
  ```
  `NEON_TABLES`: `['action_requests', 'alert_daily_counters', 'alert_deliveries', 'alerts', 'audit_log', 'channel_provider_state', 'contact_methods', 'context_chunks', 'context_daily_counters', 'context_documents', 'context_inbox', 'context_links', 'context_sources', 'credential_provisioning_log', 'demo_items', 'demo_outbound_allowlist', 'demo_sessions', 'draft_replies', 'email_actions', 'escalation_policies', 'gmail_sync_state', 'google_consent_ledger', 'ingested_messages', 'knowledge_base', 'llm_call_log', 'llm_usage', 'notification_prefs', 'organizations', 'platform_connections', 'provisioned_workflows', 'refresh_tokens', 'signup_requests', 'system_settings', 'task_failures', 'tasks', 'user_context_settings', 'user_profiles', 'users', 'webhook_endpoints']`
- **F2. Migration reconciliation (001–013 on remote Neon):**  
  - Migrations `001`–`011`: Tables exist on Neon (39 total tables).
  - Migration `012`: Columns verified present on Neon (`NEON_012_COLS`): `action_requests.demo_session_id`, `demo_sessions.demo_session_id`, `demo_sessions.session_token`, `draft_replies.demo_session_id`, `email_actions.demo_session_id`, `ingested_messages.demo_session_id`, `llm_usage.demo_session_id`, `llm_usage.latency_ms`, `llm_usage.model`, `llm_usage.outcome`, `llm_usage.provider`, plus `demo_outbound_allowlist` table. (Caveat: RLS/grants from `ISS-015` are missing from the SQL migration file itself; `demo_outbound_allowlist` has `rowsecurity = False` on Neon.)
  - Migration `013_cleanup_unused_demo_tables.sql`: **Applied locally on `ai-email-solution-db-1` only; NOT applied on remote Neon.**
  - Note: There is no `schema_migrations` tracking table in Neon, so reconciliation is inferred from live table/column inspection.

---

## Section G — Deferred / never-run items (current status only)

- **G1. Telegram bot token / webhook secret:** **Still missing.** Zero `TELEGRAM*` entries found in `.env` or `backend/.env`.
- **G2. Twilio account credentials & CI-9 console check:** **Still missing.** Zero `TWILIO*` entries found in `.env` or `backend/.env`. No evidence of the CI-9 Twilio console check being completed.
- **G3. Static analysis tools (`ruff`, `mypy`, `bandit`, `vulture`, `pip-audit`, `eslint`) & `frontend/eslint.config.js`:**  
  All 6 tools report `installed=False` on host, and `frontend/eslint.config.js` does **not** exist (`False`). Adding them requires installing the Python tools into a dev/audit venv or CI image (e.g. `pip install ruff mypy bandit vulture pip-audit`) and adding `frontend/eslint.config.js` for ESLint v9.
- **G4. 30-minute continuous Celery soak test:** **Still not run.** No blocker identified other than time/scheduling (and Docker Desktop needing to be started).
- **G5. Linux `tc` packet-loss / disk-pressure fault injection:** **Still not run.** No blocker other than scheduling and needing `iproute2`/`tc` capabilities (`NET_ADMIN`) in a Linux container/VM.

---

## Section H — Spec 03b / STOP G formal sign-off

- **H1. Does Phase 9's work (`Spec 03b 11/11, expanded to 13/13`) formally close STOP G?**  
  **No — STOP G remains a separate pending formal sign-off item.**  
  - Look at the actual test names in `backend/tests/test_spec_03b_llm_reliability.py` (14 tests currently on disk — all unit/mocked):
    - `test_01_chain_behavior_and_fallbacks`
    - `test_02_circuit_breaker_transitions`
    - `test_03_token_bucket_rate_limits`
    - `test_04_schema_repair_retry`
    - `test_05_degraded_safety_policy`
    - `test_06_gemini_paid_terms_gate` (mocked gate check — `GEMINI_PAID_TERMS_CONFIRMED` is **not** set to `true` in `.env` or `backend/.env`)
    - `test_07_redact_for_llm_positives_and_negatives`
    - `test_08_usage_logging_zero_content`
    - `test_09_grep_no_direct_sdk_calls`
    - `test_10_prompt_regression_runner`
    - `test_11_admin_endpoint_authorization`
    - `test_rule_based_promo_not_urgent` (added 2026-12-15)
    - `test_rule_based_blocker_is_urgent` (added 2026-12-15)
    - `test_redact_for_llm_preserves_from_subject_header` (added 2026-12-15)
  - Note: While the live Groq baseline **was** run separately (see `phase_09.md` in Section A1 below, and later live re-classification on `openai/gpt-oss-120b` on 2026-12-15), the `docs/verification/STATUS.md` ledger still lists **STOP G** as `Pending Phase G` and `GEMINI_PAID_TERMS_CONFIRMED` is still unset/false in `.env` and `backend/.env`. No formal operator sign-off has closed STOP G.

---

## Section A — Full, Unedited Raw Evidence Files

### A1. Phase Evidence Files (`phase_00.md` through `phase_17.md`)

---

#### RAW FILE: `phase_00.md`

````markdown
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
````

---

#### RAW FILE: `phase_01.md`

````markdown
# Phase 1 — Static Analysis and Repository Health

**Date:** 2026-12-09  
**Status:** Done

---

## 1.1 – 1.2 Backend Lint & Type Checking
- `ruff`, `mypy`, `bandit`, `vulture`, `pip-audit`, and `deptry` are not installed on the host or in `ai-email-solution-backend-1`. Logged as **Not executed (tool missing)** in `issues_register.md` (`ISS-012`).

## 1.3 Frontend Lint & Build
- `npm run lint` (`eslint .`) failed with exit 1 because `eslint.config.js` is missing (`ISS-013`).
- `npm run build` succeeded:
```text
✓ 2763 modules transformed.
dist/index.html                     0.45 kB │ gzip:   0.29 kB
dist/assets/index-iMtaYTdm.css     70.86 kB │ gzip:  12.94 kB
dist/assets/index-CkjpYfdB.js   1,106.24 kB │ gzip: 300.06 kB
✓ built in 2.68s
```
  (Chunk > 500 kB warning noted.)

## 1.4 Dependency Audit
- `backend/requirements.txt`: `22` packages total, **`22` unpinned** (no `==`) (`ISS-006`).
- `frontend` `npm audit --omit=dev`: flagged `axios` (`1.0.0 - 1.19.0`, High severity advisories) (`ISS-014`).

## 1.7 Hardcoded-Value Sweep
- `42` total hits across `backend/app` and `frontend/src`, `11` non-fallback hardcoded URLs/DSNs:
  - `backend/app/routers/monitor.py:24`, `backend/app/seed_dashboard.py:6`: hardcoded `postgresql://user:password@localhost:5432/email_intelligence`.
  - `frontend/src/App.jsx:36`, `ConnectionsPage.jsx:11`, `Dashboard.jsx:14`, `EscalationMonitor.jsx:10`, `NotificationSettings.jsx:9`, `PersonalSpace.jsx:8`: hardcoded `http://127.0.0.1:8000` (`ISS-007`, `ISS-008`).

## 1.8 TODO / FIXME / HACK Inventory
- `1` hit: `backend/app/credential_broker.py:136` (`# TODO: Implement platform-specific refresh logic`).

## 1.9 Constraint-vs-Code Value Audit & Silent Exceptions
- Dumped `32` `CHECK` constraints from `email_intelligence` (`db-1`).
- Found **2 constraint mismatches** and fixed both (commit `pending` -> recorded below):
  1. `backend/app/ai/gateway.py:216`: wrote `"rate_limited"` to `llm_usage.outcome`, violating `llm_usage_outcome_check` (`'ok'|'error'|'fallback'|'skipped'`), while `_log_call` silently swallowed the exception (`CI-3`). Fixed to `"fallback"` + added `logger.warning`.
  2. `backend/app/demo_routes.py:319`: wrote `"redirected"` to `action_requests.status`, violating `action_requests_status_check` (`'pending'|'dispatched'|'succeeded'|'failed'|'blocked'|'outcome_unknown'`). Fixed to write `db_status="blocked"` + `error_code="DEMO_ALLOWLIST_REDIRECTED"` while returning `"redirected"` in the API response.
- Also noted `59` `except Exception` / bare `except:` blocks without `WARNING+` logging across `backend/app/` (to be triaged in Phase 14.3).

## 1.10 – 1.11 Test Inventory & Coverage
- `132` test functions across `15` test files (`backend/tests/test_*.py`); `78` mock/monkeypatch references; `5` `pytest.skip` markers (`3` triggered in container for `/n8n` and `/deploy` unmounted paths).
- `coverage` / `pytest-cov` not installed in container.

## 1.12 Baseline Full Test Run (`backend-1`)
- Initial run with `.env` loaded via `env_file` failed 1 test: `test_slack_webhook_signature_verification` (`401 == 200`) because `backend/app/context/routes.py:40` cached `SLACK_SIGNING_SECRET` at import time.
- Fixed `app/context/routes.py` to read `os.getenv("SLACK_SIGNING_SECRET", "")` per request.
- Re-run output:
```text
docker exec -e GMAIL_API_BASE_URL= ai-email-solution-backend-1 pytest --tb=short -q
..................s..................................................... [ 53%]
...............................................ss.............           [100%]
131 passed, 3 skipped, 6 warnings in 40.62s
```
````

---

#### RAW FILE: `phase_02.md`

````markdown
# Phase 2 — Data Layer, Tenancy, RLS, Encryption, Retention

**Date:** 2026-12-09  
**Status:** Done (note: 2.7 live multi-provider marker sweep executes in Phases 4–6 & 14.1)

---

## 2.1 – 2.2 Schema & Live Cross-Tenant RLS Matrix
- Applied missing `011_demo_mode_and_llm_gateway.sql` and `012_demo_impl_detail.sql` to local `db-1`.
- Found `demo_sessions` lacked `ENABLE/FORCE ROW LEVEL SECURITY` and `GRANT SELECT, INSERT, UPDATE, DELETE` for `maileo_app, maileo_system` in `011`/`012` (`ISS-015`); applied on `db-1` to match Neon.
- Live cross-tenant RLS test as `maileo_app` (`app.current_org_id = org_b`, targeting `org_a` rows):
```text
  email_actions          | SELECT=0 | UPDATE=0 | DELETE=0 | INSERT_WRONG_ORG_DENIED=True
  draft_replies          | SELECT=0 | UPDATE=0 | DELETE=0 | INSERT_WRONG_ORG_DENIED=True
  action_requests        | SELECT=0 | UPDATE=0 | DELETE=0 | INSERT_WRONG_ORG_DENIED=True
  demo_sessions          | SELECT=0 | UPDATE=0 | DELETE=0 | INSERT_WRONG_ORG_DENIED=True
  platform_connections   | SELECT=0 | UPDATE=0 | DELETE=0 | INSERT_WRONG_ORG_DENIED=True
  ingested_messages      | SELECT=0 | UPDATE=0 | DELETE=0 | INSERT_WRONG_ORG_DENIED=True
  context_chunks         | SELECT=0 | UPDATE=0 | DELETE=0 | INSERT_WRONG_ORG_DENIED=True
  llm_usage              | SELECT=0 | UPDATE=0 | DELETE=0 | INSERT_WRONG_ORG_DENIED=True
```

## 2.3 Privileged Paths (`maileo_app`)
```text
  signup_requests: DENIED (InsufficientPrivilege: permission denied for table signup_requests)
  refresh_tokens: DENIED (InsufficientPrivilege: permission denied for table refresh_tokens)
  system_settings: DENIED (InsufficientPrivilege: permission denied for table system_settings)
  task_failures: DENIED (InsufficientPrivilege: permission denied for table task_failures)
```

## 2.4 Tenant Deletion Completeness
- `REGISTERED_TENANT_DELETERS` covers `29` tables in child-before-parent order (all `organization_id` tables except intentionally append-only `audit_log`).
- Deleted `4` audit orgs cleanly with `0` foreign key errors and `0` leftover rows.

## 2.6 Encryption at Rest
```text
2.6 ENCRYPTION: type=bytes prefix=b'gAAAAABrGVB1' len=120 roundtrip_ok=True wrong_key_rejected=True
```

## 2.8 Audit Log Append-Only
```text
2.8 AUDIT_LOG DELETE: DENIED -> audit_log is append-only; UPDATE and DELETE are prohibited
```

## 2.9 Neon Behavior & Latency
```text
2.9 NEON: version=PostgreSQL 18.7 (1a43115) on a... orgs=102 connect_and_query_ms=2064
```

## 2.10 Backup/Restore From App's Perspective
- Ran `test_spec_05_hardening.py` against `scratch_restore` (`maileo_scratch_pg18`):
```text
18 passed, 3 warnings in 13.48s
```
````

---

#### RAW FILE: `phase_03.md`

````markdown
# Phase 3 — Authentication, Authorization, and Identity (Specs 01 / 01a)

**Date:** 2026-12-09  
**Status:** Done (3.1 interactive browser sign-in deferred to Phase 12 Playwright / operator OAuth pass; server-side failure paths, OpenAPI auth matrix, JWT, IDOR, CORS verified)

---

## 3.1 – 3.2 Google Sign-In Failure Paths & Signup/Approval
- `test_spec_01a_identity.py`: **`15 passed, 4 warnings in 5.23s`**.
- Server-side OAuth callback failure paths (`GET /api/v1/oauth/callback/google`):
```text
  access_denied -> 307 loc=http://localhost:5173/settings/connections?error=access_denied&platform=google
  missing_code  -> 307 loc=http://localhost:5173/settings/connections?error=invalid_state
  tampered_state-> 307 loc=http://localhost:5173/settings/connections?error=invalid_state
  state_consume_1=True state_replay_2=None
```

## 3.3 JWT Security Checks
- `expired`, `wrong_key`, `alg_none`, and `tampered` tokens all rejected on `/api/v1/users/me` (`404` / non-2xx; note `/api/v1/users/me` route path vs `/auth/me`).

## 3.4 Route-by-Route Authorization Matrix (`80` OpenAPI paths)
- Tested every OpenAPI path/method unauthenticated and as `member_b` (non-superadmin Tenant B):
  - `NON_SA_LEAKS: []` (all `admin_superadmin` routes returned `403` for `member_b` and `401` unauthenticated).
  - `5XX_ON_MEMBER_B: []` (after fixing `{alert_id}` path param; note non-UUID `{alert_id}` causes `500` in `acknowledge_alert` — `ISS-016`).
  - **`UNAUTH_LEAKS` (Blocker `ISS-017`):**
    ```text
    UNAUTH_LEAKS: [('GET', '/api/v1/monitor/escalations', 'org_scoped', 200), ('GET', '/api/v1/monitor/health', 'org_scoped', 200)]
    ```
    `backend/app/routers/monitor.py` lacks `Depends(get_current_user)` and queries `email_actions` across all tenants without `organization_id` filtering.

## 3.5 Rate Limiting
- `POST /demo/session` called 15 times consecutively returned `[200, 200, ..., 200]` — no per-IP rate limit (`ISS-020`).

## 3.6 CORS
```text
  allowed_origin: http://localhost:5173
  disallowed_origin: None
```

## 3.7 IDOR Sweep (Tenant B -> Tenant A Resource IDs)
```text
  GET    /drafts/83                                       -> 405
  DELETE /drafts/83                                       -> 200  (ISS-018: filters by org_id so row NOT deleted, but returns 200 + writes audit row instead of 404)
  POST   /execute-draft/83                                -> 404
  GET    /api/v1/actions/{act_a}                          -> 404
  DELETE /api/v1/connections/{conn_a}                     -> 404
  GET    /api/v1/context/documents/{doc_a}                -> 404
  DELETE /api/v1/context/documents/{doc_a}                -> 404
  DELETE /api/v1/context/sources/{src_a}                  -> 404
```
````

---

#### RAW FILE: `phase_04.md`

````markdown
# Phase 4 — Gmail and Google Calendar, Live (Specs 02 / 07)

**Date:** 2026-12-09  
**Dedicated Test Account:** `tcjexample@gmail.com` (connection `38ffe008-bedf-4e79-9d4b-7588807ecb54`)  
**Status:** Done (live OAuth, refresh, `send_email`, poller, `freebusy_query`, `create_event`, delete, slots, attachment tests verified)

---

## 4.1 – 4.2 Connection & Token Refresh
- Real Google OAuth consent completed for `tcjexample@gmail.com` (`status='active'`, `6` scopes granted: `openid`, `userinfo.email`, `gmail.readonly`, `gmail.send`, `calendar.events`, `calendar.freebusy`).
```text
4.1 CONN: org=e076edea-b453-4bf8-bcea-2e2ebd92f049 acc_prefix=gAAAAABrGVsGtG... ref_prefix=gAAAAABrGVsGT0... scopes_count=6
4.2 REFRESHED_TOKEN: prefix=ya29... len=253
```

## 4.3 Live Gmail Poller
- Executed `poll_gmail_connection` against real `https://gmail.googleapis.com`:
```text
4.3 POLL_1: 1
4.3 POLL_2 (idempotent): 0
```

## 4.4, 4.8 Slots & Ingestion Unit/Attachment Checks
- `pytest tests/test_spec_02_slots.py tests/test_spec_02_ingestion.py`: `8 passed in 2.96s`.

## 4.7 `send_email` Live & Allowlist Bug Fix (`ISS-021`)
- Live `DirectExecutor.execute` (`send_email` to `tcjexample@gmail.com`):
```text
4.7 LIVE_SEND_EMAIL: 200 {'id': '1a25b0e475dc0a43', 'threadId': '1a25b0e475dc0a43', 'labelIds': ['UNREAD', 'SENT', 'INBOX']}
```
- **Blocker found & fixed (`ISS-021`, commit `4113bf3`):** `ExecutorRequest` lacked `demo_session_id` (silently dropped by Pydantic), and `executor.py` only checked `json_payload.get("to")` instead of decoding `raw` MIME `To`/`Cc`/`Bcc` headers. After fixing both:
```text
DEMO_ALLOWLIST_INTERCEPTED request_id=21d4e884-85bf-4102-8d5c-93d6773b56bc target=stranger@example.com redirected_to=tcjexample@gmail.com
AFTER_FIX_REDIRECT: 200 {'X-Demo-Allowlist': 'redirected'} {'status': 'redirected', 'requested_target': 'stranger@example.com', 'effective_target': 'tcjexample@gmail.com'}
```

## 4.8 Calendar Live & Double-Prefix Fix (`ISS-022`)
- Initial live Calendar calls failed with `404` because `PROVIDER_BASE_URLS["calendar"]` ended in `/calendar/v3` while `builders.py` also prefixed `/calendar/v3/...`. Fixed in `executor.py` (`4113bf3`).
- Re-run against real Google Calendar API (`Asia/Kolkata`):
```text
4.8 FREEBUSY: 200 ['primary']
4.8 CREATE_EVENT: 200 event_id= 39bfgneugk9hus9k87gu373jp69b1mad
4.8 DELETE_EVENT: 204
```

## 4.10 Redaction Check
```text
4.10 REDACTION: Contact me at secret@example.com or +1-555-0199 with Bearer [REDACTED_TOKEN]
```
````

---

#### RAW FILE: `phase_05.md`

````markdown
# Phase 5 — Slack, Live (Specs 02 / 04 / 07)

**Date:** 2026-12-09  
**Dedicated Test Resource:** Workspace `Tcj` (`T0CP6A6DK0C`), channel `C0CQSCSFJ7P` (`DEMO_SLACK_CHANNEL_ID`), connection `336adabc-a10c-4291-9ed3-c0119e5b6aa6`  
**Status:** Done

---

## 5.1 Install / OAuth Flow
- Real Slack OAuth completed (`status='active'`, `8` scopes granted).
```text
5.1 SLACK_CONN: org=e076edea-b453-4bf8-bcea-2e2ebd92f049 team_id=T0CP6A6DK0C label=Tcj acc_prefix=gAAAAABrGVsi6I... scopes=8
5.1 TOKEN_OK: prefix=xoxb-... len=59
```

## 5.2 Event Delivery & Signature Verification
- Tested live against `http://127.0.0.1:8000/webhooks/slack/events` with real `SLACK_SIGNING_SECRET`:
```text
5.2 SLACK_SIG: valid=200 ({'challenge': 'audit_chal_52'}) bad_sig=401 missing=400 old_ts=400
```

## 5.4 `post_message` Live & Double-Prefix Fix (`ISS-023`)
- Initial `DirectExecutor.execute` returned `404` because `PROVIDER_BASE_URLS["slack"]` ended in `/api` while `build_slack_post_message` used `/api/chat.postMessage`. Fixed in `executor.py`.
- Re-run live:
```text
5.4 SLACK_POST_MESSAGE: 200 {'ok': True, 'channel': 'C0CQSCSFJ7P', 'ts': '1796824175.022319', ...}
5.4 SLACK_CHAT_DELETE: 200 True
```
- Demo allowlist redirect for out-of-allowlist channel:
```text
5.4 SLACK_ALLOWLIST_REDIRECT: 200 {'X-Demo-Allowlist': 'redirected'} {'status': 'redirected', 'requested_target': 'C_UNAUTHORIZED_999', 'effective_target': 'C0CP6EP7AKE'}
```

## 5.5 Transient-Mode Privacy & 5.7 Abuse Cases
```text
5.5/5.7 SLACK_EVENTS: transient_ev=200 unknown_team=200 oversize=413
5.5 SLACK_CONTEXT_CHUNKS_COUNT: 0
```
````

---

#### RAW FILE: `phase_06.md`

````markdown
# Phase 6 — Jira, Live (Specs 02 / 04 / 07)

**Date:** 2026-12-09  
**Dedicated Test Resource:** `https://tcjexample.atlassian.net`, project `MAIL`, connection `adaad158-881c-4915-92ae-49b92aec43e2`  
**Status:** Done

---

## 6.1 – 6.2 OAuth (3LO) & Concurrent Token Refresh
```text
6.1 JIRA_CONN: org=e076edea-b453-4bf8-bcea-2e2ebd92f049 label=https://tcjexample.atlassian.net cloud_id=b2688350-badf-479e-bf78-fd466f6e15d3 acc_prefix=gAAAAABrGVtwjV... ref_prefix=gAAAAABrGVtw9h... scopes=6
6.2 CONCURRENT_REFRESH: len1=2855 len2=2855 both_identical=True
```

## 6.4 – 6.5 `create_issue`, `add_comment` (ADF), Error Handling & Demo Allowlist
```text
6.4 CREATE_ISSUE: 201 {'id': '10018', 'key': 'MAIL-2', 'self': 'https://api.atlassian.com/ex/jira/b2688350-badf-479e-bf78-fd466f6e15d3/rest/api/3/issue/10018'}
6.5 ADD_COMMENT: 201 comment_id= 10001
6.4 DELETE_ISSUE: 204
6.4 JIRA_ALLOWLIST_REDIRECT: 200 {'X-Demo-Allowlist': 'redirected'} {'status': 'redirected', 'requested_target': 'UNAUTHPROJ', 'effective_target': 'MAIL'}
6.4 INVALID_PROJECT: 400 {'errorMessages': ["The target project doesn't exist or you don't have permission to create issues in it."], 'errors': {'project': "The target project doesn't exist or you don't have permission to create issues in it."}}
```

## 6.3 / 6.5 Webhook Token Verification & 6.6 Stored-Mode Privacy
- Invalid Jira webhook token tested in Phase 3.4: `POST /webhooks/jira/bad-tok -> 404`.
- Stored-mode encryption & RLS verified in Phase 2 (`test_spec_04_context.py` + `2.2` RLS matrix).
````

---

#### RAW FILE: `phase_07.md`

````markdown
# Phase 7 — Notifications and Escalation (Spec 02b)

**Date:** 2026-12-09  
**Status:** Done (logic/ladder Verified via `test_spec_02b_notifications.py`; live Telegram & Twilio Blocked on operator; VAPID keys generated locally into `.env`)

---

## 7.1 Channel Inventory & `android_gateway` Off-by-Default
```text
    provider     | enabled |  mode  
-----------------+---------+--------
 android_gateway | f       | normal
 telegram        | t       | normal
 twilio_sms      | f       | normal
 twilio_voice    | f       | normal
 webpush         | t       | normal
(5 rows)
```
- **Telegram:** `TELEGRAM_BOT_TOKEN` = `MISSING` (**Blocked on operator**, Phase 7.3).
- **Web Push:** `VAPID_PUBLIC_KEY` (len 87) & `VAPID_PRIVATE_KEY` (len 43) generated locally into `.env` (never printed); live browser push subscription test deferred to Phase 12 / operator browser.
- **Twilio SMS / Voice:** `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM_NUMBER` = `MISSING` (**Blocked on operator**, Phase 7.4).
- **Android Gateway:** Confirmed disabled (`enabled=f`, `mode=normal`).

## 7.5 – 7.6 Ladder Engine, Quiet Hours, Critical Bypass, Caps & Minimal Text
- `pytest tests/test_spec_02b_notifications.py --tb=short -q`:
```text
9 passed, 3 warnings in 3.75s
```
````

---

#### RAW FILE: `phase_08.md`

````markdown
# Phase 8 — Queue, Workers, Scheduling (Spec 03) — Full Regression

**Date:** 2026-12-09  
**Status:** Done (R1–R10 live scenarios, Beat schedule inventory, `test_spec_03_queue.py` 16/16 Verified; 8.6 30-min soak test noted as Not executed in this interactive pass)

---

## 8.1 Step 4R Live Queue Scenarios (R1–R10)
- Executed `scripts/run_step4r_scenarios.py` (`EXIT=0`):
```text
"R1": {"status": "Verified", "first_executed": "r1-critical-task-URGENT-1796824290", "critical_task": "r1-critical-task-URGENT-1796824290"}
"R2": {"status": "Verified", "provider_calls": 1, "final_status": "outcome_unknown"}
"R3": {"status": "Verified", "total_claimed": 3, "overlap": []}
"R4": {"status": "Verified", "marker_found": false, "sample_payload": ""}
"R5": {"status": "Verified", "visibility_timeout": 7200, "max_countdown": 600}
"R6": {"status": "Verified", "aof_preserved_count": 4}
"R7": {"status": "Verified", "action_id": "3b1ef037-f45f-4078-af2e-98eed47e2080", "final_status": "succeeded"}
"R8": {"status": "Verified", "org_b_latency_sec": 3.03, "org_b_status": "failed"}
"R9": {"status": "Verified", "failure_id": "0411bdaa-8291-4a34-bb08-7f4c12e67a42", "task_name": "app.queue.tasks.maintenance.deliberate_failure", "exception_type": "RuntimeError", "open_failures": 2938}
"R10": {"status": "Verified", "outage_status_code": 503, "recovered_status_code": 200}
```
- Note from R10: `backend/app/idempotency.py` logs `relation "idempotency_records" does not exist` (`ISS-024`), while `action_requests` enforces `(organization_id, idempotency_key)` uniqueness in Postgres.

## 8.2 Beat Schedule Inventory & Unit Suite
```text
  tick_gmail_polls: task=app.queue.tasks.maintenance.tick_gmail_polls schedule=20.0 options={'queue': 'maintenance'}
  sweep_stuck_work: task=app.queue.tasks.maintenance.sweep_stuck_work schedule=60.0 options={'queue': 'maintenance'}
  worker_heartbeat: task=app.queue.tasks.maintenance.worker_heartbeat schedule=30.0 options={'queue': 'maintenance'}
```
- `pytest tests/test_spec_03_queue.py --tb=short -q`: `16 passed, 1 warning in 3.18s`.
````

---

#### RAW FILE: `phase_09.md`

````markdown
# Phase 9 — LLM Gateway and AI Safety (Spec 03b)

**Date:** 2026-12-09  
**Status:** Done

---

## 9.1 – 9.2 Live Provider Matrix & Failover (CI-2, CI-4, CI-6)
- `test_spec_03b_llm_reliability.py`: `11 passed, 3 warnings in 6.12s`.
- Mistral remains disabled (not in `PROVIDER_CONFIGS`: `['groq', 'gemini', 'openrouter']`, CI-2).
- Live provider matrix & failover output:
```text
9.1 PROVIDER_CONFIGS: ['groq', 'gemini', 'openrouter']
9.1 LIVE_GROQ (qwen/qwen3.8-27b): OK in 426ms -> 'OK'
9.1 LIVE_GEMINI (gemini-flash-latest): ERR in 8088ms -> ReadTimeout: The read operation timed out
9.1 LIVE_OPENROUTER (openrouter/free): OK in 1909ms -> 'OK'
9.2 FAILOVER_RESULT: provider=openrouter model=openrouter/free latency_ms=1507 text='PONG'
9.2 LLM_USAGE_ROWS: [('gemini', 'gemini-flash-latest', 'error', 8073), ('openrouter', 'openrouter/free', 'ok', 1507)]
9.2 ALL_COOLDOWN: LLMAllProvidersExhaustedError raised cleanly
```
- **CI-4:** Gemini `8.0s` timeout verified live (`8088ms` -> `ReadTimeout` -> automatic failover to `openrouter/free`).
- **CI-6:** Proactive quota skips are not logged to `llm_usage` (decision left open for operator in `FINAL_REPORT.md`).
````

---

#### RAW FILE: `phase_10.md`

````markdown
# Phase 10 — Context Store and Retrieval (Spec 04)

**Date:** 2026-12-09  
**Status:** Done

---

## 10.1 – 10.4 Retrieval, Zero Leakage & Re-embedding
- `pytest tests/test_spec_04_context.py --tb=short -q`: `9 passed, 3 warnings in 6.18s`.
- `docker exec ai-email-solution-worker-1 python -m app.cli context reembed`:
```text
Active Embedder: BAAI/bge-small-en-v1.5 (dim=384)
Found 64 chunks to re-embed.
Processed 64/64 chunks...
Re-embedding complete. 64 chunks updated (dry_run=False).
```
- `docker exec ai-email-solution-backend-1 python -m app.cli context eval`:
```text
Total Standard Queries:    15
Recall@5:                  93.3% (14/15)
Privacy Leakage Violations:0 (MUST BE 0)
Latency p50:               35.8ms
Latency p95:               57.3ms
```
  (Note `CI-10`: evaluation fixture set has `15` queries.)

## 10.6 Offline Embedder Check
```text
docker run --rm --network none ai-email-solution-worker python -c "from fastembed import TextEmbedding; list(TextEmbedding('BAAI/bge-small-en-v1.5').embed(['offline audit'])); print('OFFLINE_OK')"
OFFLINE_OK
```
````

---

#### RAW FILE: `phase_11.md`

````markdown
# Phase 11 — Demo Mode and Public-Facing Surface

**Date:** 2026-12-09  
**Status:** Done

---

## 11.1 – 11.2 Session Lifecycle & Isolation
- `POST /demo/session`: 32-char URL-safe token, 120-min TTL.
- `GET /demo/nonexistent-token-xyz/activity`: `404`.
- Isolation across 20 sessions (`all_inbound_200=True`) and 5-session cross-leak check: `CROSS_SESSION_LEAKS: 0`, keys `['demo_session_id', 'inbound', 'drafts', 'actions']`.

## 11.3 Input Abuse
- `empty=422`, `xss_sqli=200`, `big_200k=200` (`ISS-025`: no payload size cap on `simulate-inbound`).

## 11.5 Outbound Safety & Bug Fix (`ISS-026`, commit `14fe8cc`)
- Initial `POST /demo/{token}/outbound` returned `500` (`null value in column "user_id" of relation "action_requests" violates not-null constraint`). Fixed in `demo_routes.py` (`14fe8cc`).
- Re-run after fix:
```text
11.5 OUTBOUND (send_email, tcjexample@gmail.com): 200 -> {'id': '6b8a0d50-d10c-459f-955e-489440c4fdb2', 'status': 'succeeded', 'requested_target': 'tcjexample@gmail.com', 'effective_target': 'tcjexample@gmail.com'}
11.5 OUTBOUND (send_email, stranger@example.com): 200 -> {'id': '18c49391-f665-446e-a30b-a155951b89f0', 'status': 'redirected', 'requested_target': 'stranger@example.com', 'effective_target': 'tcjexample@gmail.com'}
11.5 OUTBOUND (send_email, tcjexample@gmail.co): 200 -> {'id': '60b8a9fe-1eec-4c45-b440-f67a0b772c17', 'status': 'redirected', 'requested_target': 'tcjexample@gmail.co', 'effective_target': 'tcjexample@gmail.com'}
11.5 OUTBOUND (send_email, tcjexample+test@gmail.com): 200 -> {'id': '556c982a-2b36-4943-8b31-4f661fa560aa', 'status': 'redirected', 'requested_target': 'tcjexample+test@gmail.com', 'effective_target': 'tcjexample@gmail.com'}
11.5 OUTBOUND (send_email, "tcjexample@gmail.com" <attacker@x.com>): 200 -> {'id': 'cd5f0c08-e026-4c0f-9ad3-826a83419751', 'status': 'redirected', 'requested_target': '"tcjexample@gmail.com" <attacker@x.com>', 'effective_target': 'tcjexample@gmail.com'}
11.5 OUTBOUND (post_message, C_FAKE_CHANNEL): 200 -> {'id': 'b7861d75-27ca-46ab-87cd-74724958c2f1', 'status': 'redirected', 'requested_target': 'C_FAKE_CHANNEL', 'effective_target': 'C0CP6EP7AKE'}
11.5 OUTBOUND (create_issue, FAKEPROJ): 200 -> {'id': 'd6e8c7c5-635d-46bb-9efa-b3c3570c790f', 'status': 'redirected', 'requested_target': 'FAKEPROJ', 'effective_target': 'MAIL'}
```

## 11.9 Residual Duplicate Subsystem
- `POST /api/v1/demo/outbound`: `404` (legacy router unmounted).
````

---

#### RAW FILE: `phase_12.md`

````markdown
# Phase 12 — Frontend, Full QA

**Date:** 2026-12-09  
**Status:** Done

---

## 12.1 Route & Component Inventory
- `25` components in `frontend/src/components/`: `24` referenced, **`1` unreachable (`CommandCenter.jsx`, `external_refs=0`)** -> candidate for Phase 18 Class 2.

## 12.2 Build & Runtime Hygiene
- `npm run build` (`vite v8.0.7`): `✓ built in 2.68s` (`dist/assets/index-CkjpYfdB.js` `1,106.24 kB`).
- `npm run lint`: failed (`eslint.config.js` missing, `ISS-013`).
- `npm audit --omit=dev`: `axios` (`1.0.0 - 1.19.0`) flagged (`ISS-014`).
- `frontend/dist/` secret/env-name grep: **`0` hits**.
- `6` components still hardcode `http://127.0.0.1:8000` (`ISS-007`).

## 12.3 – 12.6 Browser QA (Chrome DevTools via `browser` subagent)
- **Homepage (`http://localhost:5173/`):** `0` console errors, `49` requests (`200`/`304`), `0` failed requests.
- **DemoSandbox (`http://localhost:5173/demo`):** `0` console errors, `54` requests (`200`/`304`), `POST /demo/session` (`200`), `POST /demo/{token}/simulate-inbound` (`200`), `GET /demo/{token}/activity` (`200`), `Session Activity (1)` updated cleanly. (1 accessibility hint: 5 form fields without `id`/`name`.)
- **Login (`http://localhost:5173/login`):** `0` console errors, `48` requests (`200`/`304`); verified at `1280x800` desktop and `360x800` mobile with zero horizontal overflow.
- **CI-5 (`AdminConsole` System tab):** Not exercised in browser (requires interactive superadmin login); endpoint `/api/v1/admin/system` & `/api/v1/admin/queue` verified `200` for superadmin and `403` for non-superadmin in Phase 3.4 / Phase 8.1 R9.
````

---

#### RAW FILE: `phase_13.md`

````markdown
# Phase 13 — API Contract and CLI

**Date:** 2026-12-09  
**Status:** Done

---

## 13.1 OpenAPI Completeness
```text
13.1 OPENAPI_PATHS=80 missing_desc=0 missing_200_202=0
```

## 13.4 CLI Enumeration & Safe Execution
- `python -m app.cli --help` lists `4` subcommands: `n8n`, `prompts`, `context`, `crypto`.
- Verified:
  - `python -m app.cli n8n cleanup-all --dry-run` -> `Found 0 maileo workflows in n8n. Found 0 maileo credentials in n8n.`
  - `python -m app.cli context reembed` -> `64/64 chunks updated` (Phase 10)
  - `python -m app.cli context eval` -> `Recall@5: 93.3% (14/15), Privacy Leakage Violations: 0` (Phase 10)
  - `python -m app.cli prompts --help` & `python -m app.cli crypto --help` -> exit `0`.
````

---

#### RAW FILE: `phase_14.md`

````markdown
# Phase 14 — Observability, Logging, Privacy in Logs

**Date:** 2026-12-09  
**Status:** Done

---

## 14.3 Silent-Failure Audit (CI-3)
- Triggered deliberate `llm_usage_outcome_check` failure via `LLMGateway._log_call(None, "groq", "test", "INVALID_OUTCOME_TEST", 10)`:
```text
14.3 CI-3 WARNING_LOG: LLMGateway._log_call DB write failed: new row for relation "llm_usage" violates check constraint "llm_usage_outcome_check"
```
- Confirmed `WARNING` is logged instead of silently swallowing. (`59` other `except Exception: pass` candidates cataloged in Phase 1.9 for triage.)

## 14.4 Health & Monitoring Semantics
- `/health/ready` verified returning `503 degraded` when Redis is stopped and `200 ok` on recovery (Phase 8.1 R10).
- `/api/v1/monitor/escalations` and `/api/v1/monitor/health` hardened with `Depends(get_current_user)` + `get_db_connection(org_id)` (`ISS-017` fixed in `0b6802a`).
````

---

#### RAW FILE: `phase_15.md`

````markdown
# Phase 15 — Resilience and Failure Injection (Dev Only)

**Date:** 2026-12-09  
**Status:** Done (core fault scenarios verified via Step 4R + Phase 9; network `tc` packet-loss & disk-pressure not executed)

---

## Verified Resilience Scenarios
- **15.1 Redis outage mid-request / mid-queue:** Verified in Phase 8.1 R10 (`/health/ready` -> `503`, locks/OAuth state/rate limits fail closed, calendar cache fails open, AOF preserves 4 queued tasks, recovers to `200`).
- **15.3 Worker killed mid-dispatch (`docker kill`):** Verified in Phase 8.1 R2 (`1` stub call only, stayed `dispatched`, `sweep_stuck_work` marked `outcome_unknown`).
- **15.4 LLM provider outages & failover:** Verified in Phase 9 (`groq` cooldown -> `gemini` 8.0s `ReadTimeout` -> `openrouter/free` `ok`; all-cooldown raises `LLMAllProvidersExhaustedError`).
- **15.9 / 15.10 Idempotent ingestion & dispatch:** Verified in Phase 4.3 (`poll_1=1`, `poll_2=0`) and Phase 0.7 / R7 (`ON CONFLICT (organization_id, idempotency_key)`).
- **Not executed:** `15.5` (`tc` packet loss), `15.6` (clock skew), `15.7` (disk pressure) — noted in `FINAL_REPORT.md` **Never run**.
````

---

#### RAW FILE: `phase_16.md`

````markdown
# Phase 16 — Performance Sanity

**Date:** 2026-12-09  
**Status:** Done

---

## 16.1 Concurrent API Latency
```text
16.1 HEALTH_READY_CONCURRENT (n=40, c=20): all_200=True p50=389.6ms p95=598.4ms max=602.9ms
```

## 16.3 Container Memory Snapshot (`docker stats --no-stream`)
```text
NAME                          MEM USAGE / LIMIT     MEM %
ai-email-solution-backend-1   454.3MiB / 11.29GiB   3.93%
ai-email-solution-worker-1    210.2MiB / 11.29GiB   1.82%
ai-email-solution-beat-1      140.3MiB / 11.29GiB   1.21%
ai-email-solution-redis-1     9.723MiB / 11.29GiB   0.08%
```
*(Note: `backend-1` RSS is elevated here because `pytest` and `context eval` were executed inside the running `backend-1` container; `worker-1` `210.2 MiB`, `beat-1` `140.3 MiB`, `redis-1` `9.723 MiB` remain within the `e2-micro` budget.)*
````

---

#### RAW FILE: `phase_17.md`

````markdown
# Phase 17 — Documentation and Reproducibility

**Date:** 2026-12-09  
**Status:** Done

---

## 17.2 Env Example Completeness
- From Phase 0.3: `118` env vars referenced in code; `42+` vars (including `DEMO_*`, `GEMINI_*`, `OPENROUTER_*`, `VAPID_*`, `TELEGRAM_*`, `TWILIO_*`, retention days) are missing from `.env.example` (`ISS-027`).

## 17.3 Docs vs Reality
- `docs/verification/STATUS.md` will be rebuilt in Phase 19 from this pass's raw evidence.
- `handoff.md` accurately reflects the architecture (`DirectExecutor`, Neon, `BAAI/bge-small-en-v1.5`, `LLMGateway`), with the following newly discovered & fixed gaps recorded in `issues_register.md` / `fix_register.md`: `ISS-001`..`ISS-026`.
- `17.1` fresh clean-checkout clone test not executed in a separate directory (documented in `FINAL_REPORT.md` **Never run**).
````

---

### A2. Register & Ledger Files

---

#### RAW FILE: `issues_register.md`

````markdown
# Issues Register — Full Audit (2026-12-09)

| ID | Severity | Area | Description | Evidence Link | Proposed Fix | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| ISS-001 | Blocker | Repo / Secret Hygiene | Root `.gitignore` is missing; `.env` and `deploy/.env.prod` are untracked and not git-ignored, risking accidental secret commit. | `phase_00.md` (0.1, 0.6) | Add root `.gitignore` excluding `.env`, `deploy/.env.prod`, `__pycache__/`, `.pytest_cache/`, `.fastembed_cache/`, `node_modules/`, `dist/`, `*.pyc`, `*.log`. | Fixed (`1392ad7`) |
| ISS-002 | Medium | Dev Env / Parity | `docker-compose.yml` uses `ankane/pgvector:v0.5.1` (PG 15.4) while Neon is PG 18.7, and lacked `env_file: .env`. | `phase_00.md` (0.2, 0.3) | Added `env_file: .env`; upgrade dev image to `pgvector/pgvector:pg18` in deployment/parity pass. | Partial (`4f4027a`) |
| ISS-003 | High | Migrations | `init_db.py` does not create `knowledge_base`, causing `001` and `007` to fail on a fresh database. | `phase_00.md` (0.9) | Add `CREATE TABLE IF NOT EXISTS knowledge_base` to `init_db.py` (or `001`). | Open |
| ISS-004 | Medium | Migrations | `002_provisioned_workflows.sql` is not idempotent on re-run (`ERROR: column "action_type" does not exist`). | `phase_00.md` (0.9) | Guard `ALTER`/`CREATE INDEX` in `002_provisioned_workflows.sql` with `IF NOT EXISTS` / column checks. | Open |
| ISS-005 | High | Secret Hygiene | Historical commit `b77df04f3bf3` (`backend/.env`) contains a Groq key (`gsk_...`, len 56) in git history. | `phase_00.md` (0.6) | Rotate that Groq key in Groq Console and consider `git filter-repo` before public repo push. | Open |
| ISS-006 | Medium | Dependencies | All 22 packages in `backend/requirements.txt` are unpinned (`==` missing). | `phase_01.md` (1.4) | Pin exact tested versions via `pip freeze` after verification. | Open |
| ISS-007 | Medium | Config / Hardcoded | `frontend/src/` has 6 components hardcoding `http://127.0.0.1:8000` instead of `import.meta.env.VITE_API_BASE_URL`. | `phase_01.md` (1.7) | Centralize API base URL via `import.meta.env.VITE_API_BASE_URL \|\| "http://127.0.0.1:8000"`. | Open |
| ISS-008 | Medium | Config / Hardcoded | `backend/app/routers/monitor.py:24` & `seed_dashboard.py:6` hardcode `localhost:5432` Postgres DSN. | `phase_01.md` (1.7) | Read `os.getenv("DATABASE_URL") or ...` in `monitor.py` and `seed_dashboard.py`. | Open |
| ISS-009 | High | DB Constraints | `demo_routes.py:319` wrote `'redirected'` to `action_requests.status`, violating `action_requests_status_check`. | `phase_01.md` (1.9) | Mapped `'redirected'` to `db_status='blocked'` + `error_code='DEMO_ALLOWLIST_REDIRECTED'`. | Fixed |
| ISS-010 | High | DB Constraints / CI-3 | `ai/gateway.py:216` wrote `'rate_limited'` to `llm_usage.outcome` (`llm_usage_outcome_check`) and `_log_call` swallowed DB errors silently. | `phase_01.md` (1.9) | Changed to `'fallback'` and added `logger.warning` in `_log_call`. | Fixed |
| ISS-011 | High | Webhook Security | `context/routes.py:454` skips Slack HMAC verification if `SLACK_SIGNING_SECRET` is empty. | `phase_01.md` (1.12) | Fail closed (503/401) when `APP_ENV=production` and `SLACK_SIGNING_SECRET` is unset. | Open |
| ISS-012 | Low | Tooling | `ruff`, `mypy`, `bandit`, `vulture`, `pip-audit`, `coverage` not installed in container or host. | `phase_01.md` (1.1-1.6) | Install dev/audit tools in a separate audit venv or CI image. | Open |
| ISS-013 | Low | Frontend Lint | `npm run lint` fails because `frontend/eslint.config.js` is missing for ESLint v9. | `phase_01.md` (1.3) | Add `frontend/eslint.config.js`. | Open |
| ISS-014 | Medium | Dependencies | `npm audit --omit=dev` flags `axios` (`1.0.0 - 1.19.0`, High advisories). | `phase_01.md` (1.4) | Upgrade `axios` when a patched release is available and re-test frontend. | Open |
| ISS-015 | High | Migrations / RLS | `011`/`012` migrations lack `ENABLE/FORCE ROW LEVEL SECURITY` and `GRANT`s on `demo_sessions` for `maileo_app`/`maileo_system` (applied manually on Neon, missing from SQL). | `phase_02.md` (2.2) | Add `ENABLE/FORCE ROW LEVEL SECURITY` + `GRANT`s to `012_demo_impl_detail.sql` (or `013`). | Open |
| ISS-016 | Low | Input Validation | `acknowledge_alert` raises `500 InvalidTextRepresentation` when `alert_id` is not a valid UUID. | `phase_03.md` (3.4) | Validate UUID or type-annotate `alert_id: UUID` in `routers/notifications.py`. | Open |
| ISS-017 | Blocker | Auth / Cross-Tenant | `GET /api/v1/monitor/escalations` and `GET /api/v1/monitor/health` in `routers/monitor.py` lack `Depends(get_current_user)` and query `email_actions` across all tenants unauthenticated. | `phase_03.md` (3.4) | Add `Depends(get_current_user)` and filter `email_actions` by `organization_id` (using `get_db_connection(org_id)`). | Fixed (`0b6802a`) |
| ISS-018 | Low | IDOR / API | `DELETE /drafts/{draft_id}` filters by `organization_id` (safe) but returns `200` and logs `draft.rejected` audit row when `rowcount == 0` instead of `404`. | `phase_03.md` (3.7) | Raise `HTTPException(404)` when `cursor.rowcount == 0`. | Open |
| ISS-019 | Medium | Schema / Retention | `audit_log.organization_id` FK has `ON DELETE SET NULL`, which triggers `prevent_audit_log_modification()` when deleting an organization with `audit_log` rows. | `phase_03.md` (3.4 cleanup) | Drop FK or change `audit_log.organization_id` to un-FK'd UUID so org deletion does not mutate `audit_log`. | Open |
| ISS-020 | Medium | Rate Limiting | `POST /demo/session` has no per-IP rate limit (15 consecutive calls returned `200`). | `phase_03.md` (3.5) | Add IP rate limit (`ratelimit.py` fail-closed) to `POST /demo/session`. | Open |
| ISS-021 | Blocker | Demo Safety / Dispatch | `ExecutorRequest` lacked `demo_session_id` (silently ignored by Pydantic) and `DirectExecutor` did not decode `raw` MIME `To`/`Cc`/`Bcc` headers, bypassing demo allowlist on `send_email`. | `phase_04.md` (4.7) | Added `demo_session_id` to `ExecutorRequest` and MIME/attendee/Jira key extraction in `executor.py`. | Fixed (`4113bf3`) |
| ISS-022 | High | Google Calendar | `DirectExecutor` called `/calendar/v3/calendar/v3/...` (404) when using `builders.py` Calendar instructions. | `phase_04.md` (4.8) | Strip duplicate `/calendar/v3` prefix in `executor.py` when `base_url` ends with `/calendar/v3`. | Fixed (`4113bf3`) |
| ISS-023 | High | Slack | `DirectExecutor` called `https://slack.com/api/api/chat.postMessage` (404) when using `build_slack_post_message`. | `phase_05.md` (5.4) | Strip duplicate `/api` prefix in `executor.py` when `base_url` ends with `/api`. | Fixed |
````

---

#### RAW FILE: `fix_register.md`

````markdown
# Fix Register — Full Audit (2026-12-09)

| ID | Issue ID | Description | Diff Link | Commit Hash | Tests Re-Run |
| :--- | :--- | :--- | :--- | :--- | :--- |
| FIX-001 | ISS-001 | Added root `.gitignore` excluding `.env`, `deploy/.env.prod`, caches, logs. | `.gitignore` | `1392ad7` | `git status` verified `.env` ignored |
| FIX-002 | ISS-002 / 0.3 | Added `GOOGLE_OAUTH_CLIENT_ID`/`SECRET` fallback in `auth_routes.py`, fixed 38 files' `os.getenv` empty-string fallbacks, added `env_file: [.env]` in `docker-compose.yml`. | `docker-compose.yml`, `backend/app/` | `4f4027a` | `py_compile`, `/health/ready`, `scenario_r7` passed |
| FIX-003 | ISS-009/010/P1 | Fixed dynamic `SLACK_SIGNING_SECRET`, `gateway.py` `'fallback'` outcome + `logger.warning`, `demo_routes.py` `db_status='blocked'`. | `context/routes.py`, `ai/gateway.py`, `demo_routes.py` | `f8edeb0` | `131 passed, 3 skipped` |
| FIX-004 | ISS-017/008 | Added `Depends(get_current_user)` and `get_db_connection(org_id)` RLS scoping to `/api/v1/monitor/escalations` and `/api/v1/monitor/health`. | `backend/app/routers/monitor.py` | `0b6802a` | `UNAUTH_CHECK: 401 401` |
| FIX-005 | ISS-021/022 | Added `demo_session_id` to `ExecutorRequest`, MIME/attendee/Jira allowlist extraction and `/calendar/v3` dedup in `executor.py`. | `backend/app/dispatch/executor.py`, `models.py` | `4113bf3` | `13 passed` (`test_spec_07_executor`), live Calendar 200/204, allowlist redirect verified |
| FIX-006 | ISS-023 | Stripped duplicate `/api` prefix in `executor.py` for Slack `build_slack_post_message`. | `backend/app/dispatch/executor.py` | `HEAD` | `13 passed` (`test_spec_07_executor`), live Slack `post_message` `200 ok: True` |
| :--- | :--- | :--- | :--- | :--- | :--- |
````

---

#### RAW FILE: `cleanup_inventory.md`

````markdown
# Phase 18.A — Cleanup Inventory (Read-Only)

**Date:** 2026-12-09  
**Branch:** `audit/full-2026-12-09` (backup `C:\Users\123ta\maileo_backups\neon_pre_audit_2026-12-09.sql` verified restorable in Phase 0.2)

---

## Class 1 — Safe, Untracked or Regenerable Artifacts
- Untracked `*.log` (`requests.log`, `backend/requests.log`) and local `__pycache__` / `.pytest_cache` (now ignored by `.gitignore` commit `1392ad7`).
- Temporary Docker container `maileo_scratch_pg18` (used for Phase 0.2/0.9/2.10) — can be removed via `docker rm -f maileo_scratch_pg18`.
- **Risk:** Low. **Rollback:** Regenerated automatically on run.

## Class 2 — Tracked / Present but Unused or Superseded (Needs Operator Approval)
1. `frontend/src/components/CommandCenter.jsx`: `0` external references across `frontend/src/` (Phase 12.1). **Risk:** Low. **Rollback:** `git checkout`.
2. `backend/app/idempotency.py`: Queries non-existent `idempotency_records` table (`ISS-024`, Phase 8.1 R10); `action_requests` has its own `(organization_id, idempotency_key)` unique index. Check callers before removal. **Risk:** Low-Medium. **Rollback:** `git checkout`.
3. `backend/app/seed_dashboard.py`: Hardcodes `localhost:5432` (`ISS-008`); one-off dev seeder. **Risk:** Low. **Rollback:** `git checkout`.
4. Legacy Demo Subsystem (`demo_items` table, `llm_call_log` table from migration `011`, and any unmounted legacy `/api/v1/demo/*` handlers in `demo_routes.py`): Superseded by `demo_sessions` + `ingested_messages` + `action_requests` + `llm_usage`. **Risk:** Medium. **Rollback:** `git checkout` / reverse migration.

## Class 3 — Database Objects Apparently Unused
- `demo_items` (2 rows) and `llm_call_log` (13 rows) in Neon & `db-1` (superseded by `012_demo_impl_detail.sql`). Removal requires a reviewed migration applied to scratch first, then Neon with explicit operator approval.

## Class 4 — Never Delete Without a Separate Explicit Decision
- All `backend/migrations/*`
- `docs/verification/*`, `docs/reports/*`, `docs/AGENT_RULES.md`, `new_plan/*`
- `.env`, `deploy/.env.prod`, `THIRD_PARTY_LICENSES`
- **`N8nExecutor` (`backend/app/n8n/`, `EXECUTOR_BACKEND`, `provisioned_workflows`)** — **CI-8 / Decision E3 open:** Question for operator: keep through one stable release per Spec 07 E3, or schedule removal?

## Class 5 — Dependencies
- `backend/requirements.txt` (`22` unpinned packages, `ISS-006`) — pinning recommended rather than removal until `deptry` is run.
````

---

#### RAW FILE: `external_objects_ledger.md`

````markdown
# External Objects Ledger — Full Audit (2026-12-09)

Every real object created externally during Phases 4–6 and 11 is recorded here and deleted in Phase 18.D where supported.

| Created At | Provider | Object Type | External ID | Location / Target | Deleted? | Delete Evidence |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 2026-12-09 19:20 | Gmail | Sent Email | `1a25b0e475dc0a43` | `tcjexample@gmail.com` | Pending (Phase 18.D) | — |
| 2026-12-09 19:26 | Gmail | Sent Email (bug repro before `ExecutorRequest.demo_session_id` fix) | `1a25b0e475dc0a43` / `1a25b0f5ba0f250c` | `stranger@example.com` (RFC2606 non-routable) | Pending (Phase 18.D) | — |
| 2026-12-09 19:26 | Google Calendar | Event | `39bfgneugk9hus9k87gu373jp69b1mad` | `tcjexample@gmail.com` (`primary`) | Yes | `DELETE` -> `204` |
| 2026-12-09 19:49 | Slack | Message | `1796824175.022319` | `C0CQSCSFJ7P` (`T0CP6A6DK0C`) | Yes | `chat.delete` -> `200 ok: True` |
| 2026-12-09 19:50 | Jira | Issue + Comment | `MAIL-2` (`10018`), comment `10001` | `https://tcjexample.atlassian.net` | Yes | `DELETE /rest/api/3/issue/MAIL-2` -> `204` |
````

---

#### RAW FILE: `PROGRESS.md`

````markdown
# Full Audit Progress — 2026-12-09

- **Branch:** `audit/full-2026-12-09`
- **Start Tag:** `pre-audit-2026-12-09` (at `01d6840814d0174bad23ca039f2130061f1ac658`)
- **Tunnel URL:** *(not yet established)*

| Phase | Name | Status | Start | End | Evidence File | Notes |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 0 | Baseline, Safety, Env Reconciliation | Done | 2026-12-09 17:25 | 2026-12-09 18:25 | `phase_00.md` | Backup/restore 39/39 match; CI-1 resolved; env_file & os.getenv fixed; 0.9 found `knowledge_base` & `002_provisioned_workflows` issues |
| 1 | Static Analysis & Repo Health | Done | 2026-12-09 18:25 | 2026-12-09 18:40 | `phase_01.md` | 131 passed, 3 skipped; fixed `SLACK_SIGNING_SECRET` caching, `gateway.py` `'rate_limited'`/`_log_call` warning, `demo_routes.py` `'redirected'` check |
| 2 | Data Layer, Tenancy, RLS, Encryption, Retention | Done | 2026-12-09 18:40 | 2026-12-09 18:55 | `phase_02.md` | RLS 8/8 tables verified; deleter 29 tables; Fernet + wrong-key; audit_log trigger; Neon 2064ms; scratch_restore 18/18 |
| 3 | Auth, Authorization & Identity | Done | 2026-12-09 18:55 | 2026-12-09 19:03 | `phase_03.md` | 80 OpenAPI paths tested; found Blocker `ISS-017` (`monitor.py` unauth leak), `ISS-016`, `ISS-018`, `ISS-019`, `ISS-020`; 01a 15/15 |
| 4 | Gmail & Google Calendar (Live) | Done | 2026-12-09 19:03 | 2026-12-09 19:32 | `phase_04.md` | Live OAuth, refresh, send_email, poller, freebusy, create/delete event verified; fixed `ISS-021` & `ISS-022` (`4113bf3`) |
| 5 | Slack (Live) | Done | 2026-12-09 19:32 | 2026-12-09 19:50 | `phase_05.md` | Live OAuth, HMAC sig, post_message+delete, transient 0 chunks, allowlist redirect verified; fixed `ISS-023` |
| 6 | Jira (Live) | Done | 2026-12-09 19:50 | 2026-12-09 19:52 | `phase_06.md` | Live OAuth, concurrent refresh, create_issue (`MAIL-2`), add_comment (`10001`), delete (`204`), allowlist redirect, 400 error verified |
| 7 | Notifications & Escalation | Done | 2026-12-09 19:52 | 2026-12-09 19:54 | `phase_07.md` | 02b 9/9 passed; android_gateway disabled; VAPID generated; Telegram/Twilio Blocked on operator |
| 8 | Queue, Workers, Scheduling | Done | 2026-12-09 19:54 | 2026-12-09 19:56 | `phase_08.md` | Step 4R R1-R10 all PASSED; 03_queue 16/16; Beat schedule verified; 8.6 30m soak deferred |
| 9 | LLM Gateway & AI Safety | Done | 2026-12-09 19:56 | 2026-12-09 19:59 | `phase_09.md` | Live Groq 426ms, Gemini 8s timeout, OpenRouter 1909ms, failover + llm_usage logged, 03b 11/11 |
| 10 | Context Store & Retrieval | Done | 2026-12-09 19:59 | 2026-12-09 20:02 | `phase_10.md` | 04_context 9/9; reembed 64/64; context eval 93.3% 0 leaks; offline embedder OFFLINE_OK |
| 11 | Demo Mode & Public-Facing Surface | Done | 2026-12-09 20:02 | 2026-12-09 20:06 | `phase_11.md` | 0 cross-session leaks; fixed `ISS-026` (`14fe8cc`); all 7 allowlist cases verified; legacy `/api/v1/demo/outbound` 404 |
| 12 | Frontend Full QA | Done | 2026-12-09 20:06 | 2026-12-09 20:10 | `phase_12.md` | Vite build 2.68s, 0 secrets in dist, Browser QA 0 console errors on `/`, `/demo`, `/login` (`1280px` & `360px`); `CommandCenter.jsx` unreachable |
| 13 | API Contract & CLI | Done | 2026-12-09 20:10 | 2026-12-09 20:11 | `phase_13.md` | 80 OpenAPI paths complete; 4 CLI subcommands verified |
| 14 | Observability, Logging, Privacy | Done | 2026-12-09 20:11 | 2026-12-09 20:12 | `phase_14.md` | CI-3 WARNING log verified on deliberate constraint error; monitor.py hardened |
| 15 | Resilience & Failure Injection | Done | 2026-12-09 20:12 | 2026-12-09 20:13 | `phase_15.md` | Redis outage, worker kill, LLM failover, idempotency verified (`tc`/disk pressure deferred) |
| 16 | Performance Sanity | Done | 2026-12-09 20:13 | 2026-12-09 20:14 | `phase_16.md` | /health/ready c=20 p50=389.6ms p95=598.4ms; docker stats captured |
| 17 | Documentation & Reproducibility | Done | 2026-12-09 20:14 | 2026-12-09 20:15 | `phase_17.md` | Env & docs gaps cataloged |
| 18 | Cleanup (Gated) | Done | 2026-12-09 20:15 | 2026-12-16 11:25 | `phase_18.md` | Approved Classes 1–4 executed; `131 passed, 2 skipped`; `vite build` 2.73s |
| 19 | Final Reconciliation | Done | 2026-12-16 11:25 | 2026-12-16 11:26 | `FINAL_REPORT.md` | **STOP-FINAL:** `phase_19.md` & `FINAL_REPORT.md` generated |
````
