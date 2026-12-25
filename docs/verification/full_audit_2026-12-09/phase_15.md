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
