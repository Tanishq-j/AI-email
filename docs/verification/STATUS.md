# MAILEO VERIFICATION STATUS & SPEC LEDGER

**Last Updated:** 2026-12-21  
**Current Branch:** `audit/full-2026-12-09`  
**Architecture State:** **3-Agent LangGraph Supervisor** (`Main Agent` supervisor + `Platform Agent` (`SlackConnector`, `JiraConnector`) + `Context Agent` (`projects`, `tasks`, `schedule_items`, `project_source_links`)). `DirectExecutor` (`EXECUTOR_BACKEND=direct`) is the sole executor and the human-approval gate remains untouched. All removed n8n code paths, `cmd_n8n_*` CLI stubs, and stale `ensure_n8n_credential_synced` references are gone (**0 grep hits** across `backend/app/`). Migrations `013`, `014`, `015` are applied on both remote Neon (`37` public tables) and local `db-1`; migration `016_projects_tasks_and_agent_scaffold.sql` (adding `projects`, `tasks`, `schedule_items`, `project_source_links` with RLS) is applied and verified on local `db-1` (pending operator sign-off for remote Neon).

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
| **Demo** | Demo Mode & Allowlist | **Verified** | `013` applied on Neon & local `db-1`; `_allowlist_for` restored in `demo_routes.py`; re-verified after 3-agent refactor. |
| **MA-1** | Multi-Agent Phase 1: Data Model & Scaffold | **Verified (local `db-1`)** | `016_projects_tasks_and_agent_scaffold.sql` applied on `db-1` (`projects`, `tasks`, `schedule_items`, `project_source_links`); RLS matrix `0/0/0/t` re-verified; `langgraph==1.2.25` subgraph-as-node supervisor wired. |
| **MA-2** | Multi-Agent Phase 2: Context Agent | **Verified** | 3-way classifier (`66/66`, `100%` on curated eval set), project auto-creation/matching, task extraction & status updates, schedule derivation. |
| **MA-3** | Multi-Agent Phase 3: Platform Agent | **Verified (Slack live, Jira demo API)** | `PlatformConnector` + `SlackConnector` (`200 ok=True`) + `JiraConnector` (`201 MAIL-4`, comment `10035`); `ISS-011` (`503`) preserved; old direct Slack/Jira branches removed (`0` grep hits). |
| **MA-4** | Multi-Agent Phase 4: Supervisor Refactor | **Verified** | 16 multi-agent handoff adversarial tests, 3-channel approval-gate E2E, and demo allowlist re-verification passed. |
| **MA-5** | Multi-Agent Phase 5: Task/Schedule UI | **Verified** | `Projects.jsx` + `/api/v1/projects`, `/api/v1/tasks`, `/api/v1/schedule-items` API + RLS tests; browser QA (`localhost:5173/projects`) passed with `0` console errors. |
| **MA-6** | Multi-Agent Phase 6: Integration Audit | **Verified** | 5 E2E scenarios, perf sanity (`36.57ms` -> `62.52ms`), failure injection graceful degradation, and integrated browser QA passed. |

---

## 3. Remaining Open / Deferred Items

| Item | Status | Reason / Next Action |
| :--- | :--- | :--- |
| **Migration `016` on remote Neon** | Blocked on operator review | Applied and RLS-verified on local `db-1`; awaiting operator sign-off to apply to remote Neon. |
| **Jira multi-tenant OAuth (`JIRA_CLIENT_ID`)** | Blocked on operator | `JIRA_CLIENT_ID` missing in `.env`; live Jira issue/comment verified via `DEMO_JIRA_*`. |
| **Classifier & Calendar UI follow-ups** | Deferred | Classifier rule-set (`Phase 2 Part 1.2`) awaiting final threshold sign-off; full calendar-grid UI deferred (list view shipped). |
| **Part C (Git history scrub for old Groq key)** | Optional / awaiting choice | Placeholder `[ TO BE FILLED IN BY TANISHQ ]` not selected; history left untouched. |
| **Part D (Local `db-1` PG 15.4 → PG 18 volume migration)** | Optional / awaiting choice | Placeholder `[ TO BE FILLED IN BY TANISHQ ]` not selected; Neon is already PG 18. |
| **2 Gmail test messages (`1a25b0e475dc0a43`, `1a25b0f5ba0f250c`)** | Blocked on OAuth reconnect | Both `tcjexample@gmail.com` connections in `db-1` are `needs_reconnect` (7-day Testing-mode expiry). |
| **Remaining 4 build-time npm advisories** | Low runtime risk | `nanoid`, `postcss`, `source-map-js`, `vite` (build-time tools only). |
| **Remaining `mypy` type warnings** | Non-fatal baseline | 38 type/annotation errors in 17 files (**0 `name-defined`** errors). |
| **Telegram/Twilio live, 30m soak, `tc`/disk fault injection** | Deferred | Out of scope for this audit arc. |

---

## 4. Final Verification Snapshot (2026-12-21)
- `pytest --tb=short -q` (in `ai-email-solution-backend-1`): **`154 passed, 2 skipped, 3 warnings in 78.89s`**
- `cd frontend; npm run build`: **`✓ built in 1.17s`**
- `cd frontend; npm audit --omit=dev`: **`4 vulnerabilities (3 high, 1 critical)`** (build-time only; zero `axios`/`react-router`)
- `python scripts_phase2_eval.py` (in `ai-email-solution-backend-1`): **`66/66 (1.0000)`**
- `test_phase6_integration_audit.py` (in `ai-email-solution-backend-1`): **`3 passed in 9.03s`** (`single_mean_ms=36.57`, `multi_mean_ms=62.52`)
- Removed-n8n-symbol & removed-direct-Slack/Jira-symbol greps across `backend/app/`: **`0 hits`**
