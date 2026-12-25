# MAILEO — Fixes and Live Re-Verification Report

**Date:** 2026-12-05  
**Spec:** [maileo_spec_fixes_and_live_reverify.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/new_plan/maileo_spec_fixes_and_live_reverify.md)  
**Governing Rules:** [docs/AGENT_RULES.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/docs/AGENT_RULES.md)

---

## Never run
- **§6 (Real dispatch allowlist in `DirectExecutor` + live Gmail send to `tcjexample@gmail.com`):** Not wired into [executor.py](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/app/dispatch/executor.py) or executed against Gmail SMTP/API yet.

---

## Section-by-Section Status

| Section | Status | Raw Evidence / Notes |
| :--- | :--- | :--- |
| **§1 Live-Container Baseline** | **Verified** | `docker ps` confirmed `worker-1`, `beat-1`, `backend-1`, `redis-1`, `db-1` up. `docker stats --no-stream`: `worker-1` `194.1MiB`, `beat-1` `141.1MiB`, `backend-1` `189.8MiB`, `redis-1` `10.19MiB` (**~535.2 MiB** total without `db-1`). |
| **§2 `test_14_worker_kill_sweeper_mark_unknown`** | **Verified** | Updated [test_spec_03_queue.py](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/tests/test_spec_03_queue.py#L418-L428) to use `STUCK_DISPATCH_MINUTES + 1`. Re-ran in `ai-email-solution-backend-1`: `16 passed, 1 warning in 2.91s`. Operator confirmed `STUCK_DISPATCH_MINUTES=10`. |
| **§3 Spec 05 RLS & Hardening** | **Verified** | Updated `APP_DB_URL`/`SYS_DB_URL` in [test_spec_05_hardening.py](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/tests/test_spec_05_hardening.py#L41-L49), enabled RLS on `demo_sessions`, and added `"demo_sessions"` to `REGISTERED_TENANT_DELETERS` ([service.py](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/app/retention/service.py#L66)). Re-run against `NEON_DATABASE_URL`: `18 passed, 7 warnings in 74.49s`. |
| **§4 Step 4R Scenarios (R1–R10)** | **Verified** | Executed `python scripts/run_step4r_scenarios.py` against live Linux containers: `EXIT=0`. Full raw output saved to [step4r_live_evidence_2026-12-04.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/docs/verification/step4r_live_evidence_2026-12-04.md). |
| **§5 Demo-Mode Reconciliation** | **Verified** | Operator approved `/demo/*` (`demo_sessions`) as canonical. Repointed [DemoSandbox.jsx](file:///c:/Users/123ta/Projects/AI-Email-Solution/frontend/src/components/DemoSandbox.jsx) to `/demo/*` and ran `npm run build` (`✓ built in 1.73s`). Fixed `_log_call` in [gateway.py](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/app/ai/gateway.py#L120-L143) (`llm_usage` rows persisted). |
| **§6 Real Dispatch Allowlist + Gmail Send** | **Not implemented** | Pending wiring `check_demo_outbound_allowlist` into `DirectExecutor` and running 1 allowed + 1 disallowed send. |
| **§7 n8n Current State** | **Verified** | `.env` has `EXECUTOR_BACKEND=direct`; root `n8n/` contains `legacy/` and `templates/`. |
