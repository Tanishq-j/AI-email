# MAILEO — Demo Mode, Neon Migration & LLM Gateway Implementation Report

**Date:** 2026-12-04  
**Spec:** [maileo_spec_demo_and_gateway_implementation_detail.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/new_plan/maileo_spec_demo_and_gateway_implementation_detail.md)  
**Governing Rules:** [docs/AGENT_RULES.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/docs/AGENT_RULES.md)

---

## Never run
- **T6 (`LLMGateway` forced-exhaustion with `llm_quota:*` keys)** in the `2026-12-04` run: failed with `redis.exceptions.ConnectionError: Error 10061 connecting to localhost:6379` because Docker/Redis was not running.
- **`freelm` PyPI package:** Skipped adopting `freelm` in favor of our existing `httpx` adapters in [gateway.py](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/app/ai/gateway.py) (zero extra dependencies).
- **Frontend build (`npm run build`):** Not run yet for [DemoSandbox.jsx](file:///c:/Users/123ta/Projects/AI-Email-Solution/frontend/src/components/DemoSandbox.jsx).

---

## Task Status Matrix (T1–T7)

| Task | Status | Evidence / Notes |
| :--- | :--- | :--- |
| **T1 (Neon schema & suite)** | **Verified** (133/134) | Applied [012_demo_impl_detail.sql](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/migrations/012_demo_impl_detail.sql) (`demo_sessions` extended, `demo_outbound_allowlist` seeded, `demo_session_id` added to `ingested_messages`, `email_actions`, `draft_replies`, `action_requests`, and `llm_usage` extended). Full pytest against `NEON_DATABASE_URL`: `133 passed, 1 failed` (`test_14_worker_kill_sweeper_mark_unknown`). |
| **T2 & T3 (`/demo/session`, `/demo/{token}/simulate-inbound`, `/demo/{token}/activity`)** | **Verified** | Implemented in [demo_routes.py](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/app/demo_routes.py#L168-L276), mounted in [main.py](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/app/main.py#L87-L89), registered in [routes_policy.py](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/app/routes_policy.py#L138-L140). Raw output: `T2/T3 isolation: 1 1 True`. |
| **T4 (`demo_outbound_allowlist`)** | **Verified** | Seeded `demo_outbound_allowlist` on Neon; `check_demo_outbound_allowlist` returned `(False, 'tcjexample@gmail.com')` for `stranger@example.com` and `(True, 'tcjexample@gmail.com')` for `tcjexample@gmail.com`. |
| **T5 (Approval-queue backstop)** | **Implemented but unverified** | Verified earlier on `/api/v1/demo/outbound` (`pending_approval -> approved`); not re-run on `action_requests` in this pass. |
| **T6 (`LLMGateway` + `llm_quota:*` + `llm_usage`)** | **Implemented but unverified** | Implemented `LLMGateway.complete(...)`, `LLMAllProvidersExhaustedError`, `llm_quota:{provider}:{model}:*` + `demo_session:{id}:last_provider` Redis keys, and `llm_usage` logging in [gateway.py](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/app/ai/gateway.py). Blocked on Redis not running on `localhost:6379`. |
| **T7 (STOP D evidence bundle)** | **Verified** (with T6 Redis caveat) | Assembled in this report and [STATUS.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/docs/verification/STATUS.md). |

---

## Remaining Items
1. Start Docker/Redis and re-run **T6** (`LLMGateway` forced-exhaustion with `llm_quota:*` keys logged to `llm_usage`).
2. Re-run/fix `test_14_worker_kill_sweeper_mark_unknown` against `NEON_DATABASE_URL`.
3. Run `npm run build` in `frontend/` to verify [DemoSandbox.jsx](file:///c:/Users/123ta/Projects/AI-Email-Solution/frontend/src/components/DemoSandbox.jsx).
