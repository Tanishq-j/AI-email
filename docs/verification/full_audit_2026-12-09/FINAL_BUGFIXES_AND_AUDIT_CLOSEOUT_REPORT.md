# MAILEO — FINAL BUG FIXES & AUDIT-ARC CLOSEOUT REPORT

**Date:** 2026-12-21  
**Branch:** `audit/full-2026-12-09`  
**Spec:** `new_plan/maileo_spec_final_bugfixes_and_audit_closeout.md`

---

## Part A — Stale-Reference Fixes & Full Backend Sweep

### A1. Original Two Bugs Fixed
1. **`backend/app/dispatch/dispatcher.py:343`:** Removed the dead call to `ensure_n8n_credential_synced(conn_dict, token, db_conn=db_conn)` inside the 401 force-refresh branch, keeping `await get_valid_access_token(conn_id, force=True)` followed by `continue` so `DirectExecutor` retries cleanly with the refreshed token.
2. **`backend/app/queue/tasks/context_tasks.py`:** Added missing `import uuid` at top of file (fixes lines 171 and 191).

### A2. Full `backend/app/` `mypy` & Grep Sweep
- **Additional real `NameError` bugs found and fixed:**
  1. `backend/app/routers/notifications.py`: added missing `import json` and `import uuid` (lines 150, 284, 339).
  2. `backend/app/dispatcher.py`: added missing `from psycopg2.extras import RealDictCursor` (line 238).
  3. `backend/app/demo_routes.py`: restored `_allowlist_for` helper referenced by `check_demo_outbound_allowlist` line 68 (inadvertently removed in Phase 18).
- **Additional dead n8n cleanup:**
  1. `backend/app/cli.py`: removed 4 dead `cmd_n8n_*` functions (`909 -> 648` lines).
  2. `backend/app/dispatch/executor.py`: removed stale `N8nExecutor` docstring references.
- **Post-fix verification:**
  - Removed-n8n-symbol grep (`N8nExecutor|N8nClient|ensure_n8n_credential_synced|ensure_executor_workflow|N8nError|app\.n8n|cmd_n8n_`) across `backend/app/`: **`0`** hits.
  - Full `mypy --explicit-package-bases backend/app --ignore-missing-imports` across all 80 source files: **`0 name-defined errors`** (down from 43 total errors to 38 non-fatal type/annotation warnings in 17 files).

### A3. Backend Test Re-Run
```text
131 passed, 2 skipped, 6 warnings in 44.29s
```

---

## Part B — `react-router` Vulnerability Assessment & Fix

### B1. Before Upgrade (`npm audit --omit=dev`)
`react-router 6.0.0 - 7.18.4` / `react-router-dom 7.0.0-pre.0 - 7.14.1` had 14 High advisories (mostly SSR/RSC/turbo-stream and `<Link>`/`useNavigate` open redirects). Latest `7.x` release available: **`7.18.8`** (non-breaking minor/patch upgrade in same major version).

### B2. Action Taken & Verification
- Upgraded via `npm install react-router-dom@7.18.8`.
- `npm run build` -> **`✓ built in 1.80s`**.
- Re-run `npm audit --omit=dev`:
```text
nanoid  <=3.3.17 (high)
postcss  <=8.5.22 (high)
source-map-js  1.0.0 - 1.2.1 (high)
vite  8.0.0 - 8.1.6 (critical)

4 vulnerabilities (3 high, 1 critical)
```
**Both `react-router` and `react-router-dom` are completely cleared.** Remaining 4 advisories are build-time tools only (`nanoid`, `postcss`, `source-map-js`, `vite`).

*(Note: Live browser click-through smoke test was not re-run in this turn because Chrome remote debugging was previously unavailable.)*

---

## Part C — Git-History Scrub (Operator Decision Not Filled In)
**Not executed.** Spec placeholder `[ TO BE FILLED IN BY TANISHQ ]` was left blank, so git history was left untouched.

## Part D — Local `db-1` PG 15.4 → PG 18 Migration (Operator Decision Not Filled In)
**Not executed.** Spec placeholder `[ TO BE FILLED IN BY TANISHQ ]` was left blank, so local `db-1` remains on PG 15.4 (`docker-compose.yml` already points to `pgvector/pgvector:pg18`).

---

## Part E — Final Sanity Pass & Full Verbatim `docs/verification/STATUS.md`

- `docker exec -e GMAIL_API_BASE_URL= ai-email-solution-backend-1 pytest --tb=short -q` -> **`131 passed, 2 skipped, 6 warnings in 44.29s`**
- `cd frontend; npm run build` -> **`✓ built in 1.80s`**

````markdown
# MAILEO VERIFICATION STATUS & SPEC LEDGER

**Last Updated:** 2026-12-21  
**Current Branch:** `audit/full-2026-12-09`  
**Architecture State:** `DirectExecutor` (`EXECUTOR_BACKEND=direct`) is the sole executor. All removed n8n code paths, `cmd_n8n_*` CLI stubs, and stale `ensure_n8n_credential_synced` references are gone (**0 grep hits** across `backend/app/`). Migrations `013` and `014` are applied on both remote Neon (`37` public tables) and local `db-1`. Full `mypy` sweep across all 80 files in `backend/app/` reports **0 `name-defined` errors**.

---

## 1. Settled Operator Decisions & Closed Items

| Item | Status | Summary |
| :--- | :--- | :--- |
| **CI-8 (`N8nExecutor` removal)** | **Closed** | Approved `2026-12-16T16:45:06+05:30`. Zero references remain in `backend/app/` (`dispatcher.py:343`, `cli.py`, `executor.py` docstrings cleaned). |
| **STOP G (Gemini paid-terms gate)** | **Closed by operator decision** | Gemini remains free-tier/unconfirmed permanently (`GEMINI_PAID_TERMS_CONFIRMED` stays unset/false). |
| **ISS-005 (Leaked Groq key)** | **Mitigated** | Old key (`last4=yQf5` from `b77df04f3bf3`) verified live -> `401 invalid_api_key`. Part C git-history scrub still optional / awaiting operator choice. |
| **CI-1 (Dispatch-ID discrepancy)** | **Closed** | Resolved in `phase_00.md` §0.7. |
| **Part A stale-reference sweep** | **Closed** | Fixed `dispatch/dispatcher.py:343`, `queue/tasks/context_tasks.py` (`import uuid`), `routers/notifications.py` (`import json, uuid`), `app/dispatcher.py` (`RealDictCursor`), `demo_routes.py` (`_allowlist_for`), and deleted dead `cmd_n8n_*` in `cli.py`. |
| **Part B (`react-router` / `axios`)** | **Closed** | Upgraded `axios` to `1.22.0` and `react-router-dom` to `7.18.8`. `npm audit --omit=dev` now shows **0** `axios` / `react-router` advisories (only 4 build-time advisories: `nanoid`, `postcss`, `source-map-js`, `vite`). |

---

## 2. Spec Status Matrix

| Spec | Title | Status | Notes |
| :--- | :--- | :--- | :--- |
| **01** | Foundation Architecture | **Verified (scratch PG18)** | `ISS-003` & `ISS-004` verified: Pass 1 & Pass 2 both `15/15 OK` on `pgvector/pgvector:pg18`. |
| **01a** | Identity Amendments | **Verified** | `test_spec_01a_identity.py`: `15 passed`. |
| **02** | Connections, Broker & Executors | **Verified (`DirectExecutor` only)** | Zero n8n symbols remain; Slack Test Alert verified `200`. |
| **02b** | Notification Channels | Partially verified | `test_spec_02b_notifications.py`: `9 passed`; `ISS-016` (`422`) & missing `json`/`uuid` imports fixed. Telegram/Twilio live deferred. |
| **03** | Async Queue, Fairness & Dead Letters | **Verified** | Step 4R R1–R10 passed; `test_spec_03_queue.py`: `16/16`. 30m soak deferred. |
| **03b** | LLM Reliability & Fallbacks | **Verified; STOP G closed** | Groq model `openai/gpt-oss-120b`; `STOP G` closed by operator decision. |
| **04** | Context Store & Retrieval | **Verified** | `Recall@5: 93.3%`, offline FastEmbed `OFFLINE_OK`; `ISS-011` (`503`/`401`/`200`) verified; `context_tasks.py` `import uuid` fixed. |
| **05** | Hardening, Security & RLS | **Verified** | `014_demo_rls_and_grants.sql` applied on Neon & local `db-1`; local `maileo_app` RLS matrix passed; `ISS-016`/`018`/`019`/`020`/`025` verified. |
| **06** | Deployment & Operations | Partially verified | `requirements.txt` pinned (`22/22`, `pip-audit`: 0 vulns); `.env.example` expanded (`ISS-027`); Part D local `db-1` PG15→PG18 volume migration awaits operator choice. |
| **07** | Executor Decision | **Closed** | `DirectExecutor` is the sole executor; `app/n8n/` removed (CI-8 closed). |
| **Demo** | Demo Mode & Allowlist | **Verified** | `013` applied on Neon & local `db-1`; `_allowlist_for` restored in `demo_routes.py`. |

---

## 3. Remaining Open / Deferred Items

| Item | Status | Reason / Next Action |
| :--- | :--- | :--- |
| **Part C (Git history scrub for old Groq key)** | Optional / awaiting choice | Placeholder `[ TO BE FILLED IN BY TANISHQ ]` not selected; history left untouched. |
| **Part D (Local `db-1` PG 15.4 → PG 18 volume migration)** | Optional / awaiting choice | Placeholder `[ TO BE FILLED IN BY TANISHQ ]` not selected; Neon is already PG 18. |
| **2 Gmail test messages (`1a25b0e475dc0a43`, `1a25b0f5ba0f250c`)** | Blocked on OAuth reconnect | Both `tcjexample@gmail.com` connections in `db-1` are `needs_reconnect` (7-day Testing-mode expiry). |
| **Remaining 4 build-time npm advisories** | Low runtime risk | `nanoid`, `postcss`, `source-map-js`, `vite` (build-time tools only). |
| **Remaining `mypy` type warnings** | Non-fatal baseline | 38 type/annotation errors in 17 files (**0 `name-defined`** errors). |
| **Telegram/Twilio live, 30m soak, `tc`/disk fault injection** | Deferred | Out of scope for this audit arc. |

---

## 4. Final Verification Snapshot (2026-12-21)
- `pytest --tb=short -q` (in `ai-email-solution-backend-1`): **`131 passed, 2 skipped, 6 warnings in 44.29s`**
- `cd frontend; npm run build`: **`✓ built in 1.80s`**
- `cd frontend; npm audit --omit=dev`: **`4 vulnerabilities (3 high, 1 critical)`** (build-time only; zero `axios`/`react-router`)
- `mypy --explicit-package-bases backend/app --ignore-missing-imports`: **`0 name-defined errors`** (38 annotation warnings across 80 files)
- Removed-n8n-symbol grep across `backend/app/`: **`0 hits`**
````
