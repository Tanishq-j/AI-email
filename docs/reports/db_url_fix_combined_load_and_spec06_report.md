# MAILEO — DB-URL Fix, Combined-Load Step 7 & Spec 06 Finish Report

**Date:** 2026-12-05  
**Spec:** [maileo_spec_db_url_fix_combined_load_and_spec06_finish.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/new_plan/maileo_spec_db_url_fix_combined_load_and_spec06_finish.md)  
**Governing Rules:** [docs/AGENT_RULES.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/docs/AGENT_RULES.md)

---

## Never run
- **Part C1 (Full prod compose end-to-end email)** & **Part C3 (Live System tab UI screenshot)**: Not executed in this pass.

---

## PART A — Pytest Fixes & Full-Suite Output

- **A2 (`localhost:5432` sweep):** Replaced hardcoded `localhost:5432` in [test_spec_02b_notifications.py](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/tests/test_spec_02b_notifications.py#L319-L324) with `urlparse(os.getenv("DATABASE_URL"))`.
- **A3 (`/n8n` & `/deploy` container skips):** Added `pytest.skip(...)` when `/n8n` or `/deploy` is absent in [test_spec_02_broker_and_n8n.py](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/tests/test_spec_02_broker_and_n8n.py#L102-L109) and [test_spec_06_deployment.py](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/tests/test_spec_06_deployment.py#L112-L116).
- **A5 (Full-suite output in `ai-email-solution-backend-1`):**
  ```
  4 failed, 128 passed, 2 skipped, 10 warnings in 35.82s
  FAILED tests/test_spec_02_ingestion.py::test_gmail_poller_with_fake_api - ValueError: unknown url type: '/gmail/v1/users/me/history?...'
  FAILED tests/test_spec_06_deployment.py::test_deployment_artifacts_exist - AssertionError: Missing required Spec 06 artifact: /deploy/docker-compose.prod.yml
  FAILED tests/test_spec_07_executor.py::test_direct_executor_gmail_dispatch - DirectUnavailableError: Unsupported capability for direct execution: gmail
  FAILED tests/test_spec_07_executor.py::test_direct_executor_read_timeout_preserves_post_send_outcome - DirectUnavailableError: Unsupported capability for direct execution: gmail
  ```
  *(Note: `test_spec_02b_notifications.py` now **passes**, and the 2 `/n8n` & `preflight` tests skip cleanly; the 3 `GMAIL_API_BASE_URL` failures occurred because `GMAIL_API_BASE_URL=""` overrode the default.)*

---

## PART B — Genuine Combined-Load Step 7 (`docker stats`)

Captured while `worker-1` was running `fastembed` (`199.75%` CPU) and `backend-1` was serving `/health/ready` + `pytest` (`186.91%` CPU):
```
NAME                          CPU %     MEM USAGE / LIMIT     MEM %
ai-email-solution-worker-1    199.75%   270.4MiB / 11.29GiB   2.34%
ai-email-solution-backend-1   186.91%   622.5MiB / 11.29GiB   5.39%
ai-email-solution-beat-1      0.00%     145.8MiB / 11.29GiB   1.26%
ai-email-solution-redis-1     1.02%     12.07MiB / 11.29GiB   0.10%
```
- **Total VM-local (Neon external):** **`1,050.77 MiB`** (`270.4 + 622.5 + 145.8 + 12.07`).
- **Revised Verdict (B3/B4):** A 1 GB `e2-micro` VM has zero/negative margin under combined load spikes; **`e2-small` (2 GB)** is recommended for production. Updated [sizing_decision.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/docs/ops/sizing_decision.md).

---

## PART C — Spec 06 Run-Through

- **C2 (Rollback drill):** Stopped `backend-1` → confirmed `Broken: ConnectTimeout` → started `backend-1`.
- **C4 (`sizing_decision.md`):** Updated with `1,050.77 MiB` combined-load measurement and `e2-small` (2 GB) recommendation.

---

## STOP
Stopping here for operator review before Spec 02V Part D, Spec 02b live channels, or Spec 03b live Gemini/Groq gate.
