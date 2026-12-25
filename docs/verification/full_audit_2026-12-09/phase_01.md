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
