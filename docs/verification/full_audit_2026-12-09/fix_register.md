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
