# MAILEO — Gmail Bug Fix, Clean Sizing & Rollback Drill Report

**Date:** 2026-12-05  
**Spec:** [maileo_spec_gmail_bug_rollback_and_clean_sizing.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/new_plan/maileo_spec_gmail_bug_rollback_and_clean_sizing.md)  
**Governing Rules:** [docs/AGENT_RULES.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/docs/AGENT_RULES.md)

---

## Never run
- **Part C2 (Full prod compose end-to-end email)** & **Part C3 (Live System tab UI screenshot)**: Not executed in this pass.

---

## PART A — Pytest Fixes

- **A1 (`GMAIL_API_BASE_URL=""` bug):** Fixed empty-string fallback in [executor.py](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/app/dispatch/executor.py#L116) and [gmail_poller.py](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/app/ingestion/gmail_poller.py#L43) (`(os.getenv("GMAIL_API_BASE_URL") or "https://gmail.googleapis.com").rstrip("/")`).
- **A2 (`deploy/docker-compose.prod.yml`):** Confirmed present on host (`4,232` bytes in `deploy/`). Added container skip in [test_spec_06_deployment.py](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/tests/test_spec_06_deployment.py#L171-L173) when `/deploy` is not mounted.
- **Re-run output (`ai-email-solution-backend-1` with `GMAIL_API_BASE_URL=""`):**
  ```
  3 passed, 1 skipped, 18 deselected, 8 warnings in 4.17s
  ```

---

## PART B — Clean Combined-Load Measurement & RAM/Disk Breakdown

Captured with external HTTP traffic (`30x` `/health/ready` + `/`) + simultaneous `worker-1` `fastembed` embedding (no `pytest` inside `backend-1`):
```
NAME                          CPU %     MEM USAGE / LIMIT     MEM %
ai-email-solution-worker-1    195.23%   239MiB / 11.29GiB     2.07%
ai-email-solution-backend-1   26.82%    145.6MiB / 11.29GiB   1.26%
ai-email-solution-beat-1      0.00%     145.8MiB / 11.29GiB   1.26%
ai-email-solution-redis-1     0.99%     12.08MiB / 11.29GiB   0.10%
```
- **Clean Total VM-local (Neon external):** **`542.48 MiB`** (or `~597 MiB` at worker's `293.7 MiB` peak).
- **Sizing Options (Open for Operator):**
  - `e2-micro` (1 GB, Always Free): ~230–280 MiB headroom after OS overhead.
  - `e2-small` (2 GB, paid): ~1.25 GB headroom.
  - Updated [sizing_decision.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/docs/ops/sizing_decision.md).

### Per-Process RAM & Space Breakdown (Necessary vs. Cuttable)
- `worker-1` (`239–293.7 MiB` RAM, `1.02 GB` image): **Necessary** (Celery + `fastembed` ONNX model).
- `backend-1` (`145.6 MiB` RAM, `1.02 GB` image): **Necessary** (FastAPI). *Cuttable disk:* `backend-1` shares the `1.02 GB` image with `.fastembed_cache` (~130 MB) even though it doesn't load the model.
- `beat-1` (`145.8 MiB` RAM, `892 MB` image): **Necessary** (Celery beat scheduler).
- `redis-1` (`12.08 MiB` RAM): **Necessary** (broker, locks, LLM quota).
- `db-1` (`92.41 MiB` RAM): **Cut in production** (replaced by external Neon Postgres).
- `n8n/` & `N8nExecutor`: Retained for 1 release per E3; **0 MiB runtime RAM** when `EXECUTOR_BACKEND=direct`.

---

## PART C1 — Real Rollback Drill
- Tagged `ai-email-solution-backend:known-good`.
- Deployed broken release (`python -c "raise RuntimeError('Deliberate broken release v2')"`) → confirmed crash in logs.
- Rolled back to `ai-email-solution-backend:known-good` → uvicorn started and served HTTP on port `8009`.

---

## STOP
Stopping here for operator review.
