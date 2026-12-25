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
