# MAILEO MASTER HANDOFF DOCUMENT

**Last Updated:** 2026-12-03  
**Current Milestone:** Step 4R (R1–R10) **Verified** (STOP R signed off) and **n8n Removal (N1–N4)** executed. Ready for **Step 5** (Specs 04/05 live checks under `maileo_app`) OR **Demo-Mode, Neon & Multi-Provider LLM Gateway** (`new_plan/maileo_spec_demo_mode_and_llm_gateway.md`) once operator decisions **D1, D4, D5** and `.env` credentials are provided.  
**Governing Documents:**
- [docs/AGENT_RULES.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/docs/AGENT_RULES.md) (Scope control, STOP gates, 5-way vocabulary, no fake Redis/Postgres)
- [docs/verification/STATUS.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/docs/verification/STATUS.md) (Spec & verification status matrix)
- [new_plan/maileo_step4r_and_step5_brief.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/new_plan/maileo_step4r_and_step5_brief.md)
- [new_plan/maileo_spec_demo_mode_and_llm_gateway.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/new_plan/maileo_spec_demo_mode_and_llm_gateway.md)
- [docs/verification/demo_mode_and_llm_gateway_status_report.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/docs/verification/demo_mode_and_llm_gateway_status_report.md)

---

## 1. Architecture & Runtime Stack

- **Backend:** FastAPI + Celery async worker/beat (`ai-email-solution-backend-1`, `ai-email-solution-worker-1`, `ai-email-solution-beat-1`) in Linux containers built from `backend/Dockerfile`.
  - Worker flags: `-l info -Q critical,actions,pipeline,ingest,maintenance --concurrency=1 --prefetch-multiplier=1 --max-tasks-per-child=50 --max-memory-per-child=300000 --time-limit=600 --soft-time-limit=540`
- **Database:** PostgreSQL 16 + `pgvector` (`ankane/pgvector:v0.5.1`, container `ai-email-solution-db-1`, host `127.0.0.1:5433->5432`). Migrations `001`–`010` applied (35 tables, `context_chunks.embedding` is `vector(384)`).
- **Cache / Queue:** Redis 7 Alpine (`ai-email-solution-redis-1`, `127.0.0.1:6379->6379`, AOF enabled, `maxmemory 150mb`, `noeviction`).
- **Executor:** `DirectExecutor` (`EXECUTOR_BACKEND=direct`). n8n removed from runtime compose/UI/env/docs; `N8nExecutor` + `EXECUTOR_BACKEND` retained in code for 1 release per Spec 07 E3.
- **Embedder:** Local ONNX FastEmbed (`BAAI/bge-small-en-v1.5`, 384 dimensions).

---

## 2. Work Completed in This Session

### A. Step 4R — Live Queue Scenarios (R1–R10) on Real Linux Containers
Executed via [scripts/run_step4r_scenarios.py](file:///c:/Users/123ta/Projects/AI-Email-Solution/scripts/run_step4r_scenarios.py) against real `worker`, `beat`, `backend`, `redis` (AOF), and `db` containers (**STOP R signed off by operator**):
- **R1 (Priority order):** Paused worker, enqueued 5 `pipeline` + 1 `critical` task; `critical` executed first.
- **R2 (Worker kill mid-dispatch):** `docker kill` mid-call against stub on port 8088; row stayed `dispatched`, restarted worker sent 0 duplicates (1 total call), sweeper set `outcome_unknown`.
- **R3 (Beat exactness):** 3 due connections, 2 concurrent `tick_gmail_polls` threads, 0 overlap (`Tick 1: 3`, `Tick 2: 0`), SQL `next_poll_at` and worker `[TASK_START]` logs verified.
- **R4 (Content-free payloads):** Marker seeded in `email_actions`; 14 Redis keys scanned + `redis-cli lrange pipeline 0 -1` verified 0 content leaks (IDs only).
- **R5 (Visibility timeout & countdowns):** `visibility_timeout = 7200`, max retry countdown `<= 900s` (code max `600s` + `BACKOFF_STEPS` max `900s`).
- **R6 (Restart resilience & Redis AOF):** 4 queued tasks survived worker stop/start and Redis AOF restart, draining to `0`.
- **R7 (End-to-end with HTTP 202):** `poll_gmail_connection` -> `process_email` -> `email_actions (done)` -> `POST /drafts` -> `POST /execute-draft/{id}` (HTTP `202`) -> `dispatch_action` (`DirectExecutor`) -> `succeeded` + `draft_replies.status='Executed'`.
- **R8 (Fairness under flood):** Org A flooded with 30 `process_email` tasks; Org B completed in `3.03s`.
- **R9 (Failure records & superadmin view):** `deliberate_failure` recorded sanitized `task_failures` row and appeared in `GET /api/v1/admin/queue` (`open_failures: 2`).
- **R10 (Redis outage):** `/health/ready` returned `503 degraded` and recovered to `200 ok`; locks (`BrokerBusy`), OAuth state (`RuntimeError`), queue rate budget (`(False, 60.0)`), and security rate limit (`503`) all failed closed; calendar cache failed open (`None`). Fixed `get_queue_status` in `backend/app/admin_routes.py` (`r.get(...) if r else None`).

### B. Containerized Full-Suite Audit & Fixes
- Updated [backend/conftest.py](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/conftest.py) to import `fakeredis` lazily only when real Redis is unreachable (allowing `pytest` inside the production container image).
- `docker exec ai-email-solution-backend-1 pytest --tb=short -q` ran **130 tests: 121 passed, 9 failed**:
  - 3 failures: `./n8n` and `./deploy` at repo root are not mounted inside `/app` in the backend container.
  - 1 failure (`test_direct_executor_gmail_dispatch`): `docker-compose.yml` sets `GMAIL_API_BASE_URL=http://host.docker.internal:8088` for Step 4R stubbing.
  - 2 failures (`test_spec_05_hardening.py`): tests hardcode `localhost:5432` instead of `db:5432`.
  - 3 failures (**real DB grant bugs** on fresh DB): `permission denied` on `alerts`, `contact_methods`, `alert_deliveries` (`009_notification_channels.sql` runs after `007_hardening_security_and_rls.sql` without granting `maileo_app`/`maileo_system` permissions).

### C. n8n Removal (N1–N4)
- **N1 (Golden fixtures & parity):** Generated [backend/tests/fixtures/wave1_golden_requests.json](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/tests/fixtures/wave1_golden_requests.json) against a local echo `HTTPServer` for all 6 wave-1 actions (`send_email`, `freebusy_query`, `create_event`, `post_message`, `create_issue`, `add_comment`), and added golden, classification-parity, and idempotency/`outcome_unknown` tests in [backend/tests/test_spec_07_executor.py](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/tests/test_spec_07_executor.py) (**13/13 passed** locally; 15/16 passed in container with `test_spec_02_ingestion.py`). *n8n-side echo capture skipped per operator approval.*
- **N2 (Attachments & Twilio):** Added `_extract_attachment_summaries` in [backend/app/ingestion/gmail_poller.py](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/app/ingestion/gmail_poller.py) (PDF text extraction via `pypdf` + image metadata summaries) and wired into [backend/app/queue/tasks/pipeline.py](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/app/queue/tasks/pipeline.py); proved with `test_extract_pdf_and_image_attachments` (**2/2 passed**). Legacy n8n Twilio escalation ends (`LEGACY_TWILIO_ESCALATION_ENABLED=false`); replaced by Spec 02b adapters (**Blocked on operator**).
- **N3 & N4 (Removal & docs):** Removed n8n from [deploy/docker-compose.prod.yml](file:///c:/Users/123ta/Projects/AI-Email-Solution/deploy/docker-compose.prod.yml), [deploy/.env.prod.example](file:///c:/Users/123ta/Projects/AI-Email-Solution/deploy/.env.prod.example), [.env.example](file:///c:/Users/123ta/Projects/AI-Email-Solution/.env.example), [backend/app/admin_routes.py](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/app/admin_routes.py) (System overview), [frontend/src/components/AdminConsole.jsx](file:///c:/Users/123ta/Projects/AI-Email-Solution/frontend/src/components/AdminConsole.jsx), and ops docs (`executor_decision.md`, `architecture_overview.md`, `go_live_checklist.md`). Updated [docs/verification/STATUS.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/docs/verification/STATUS.md). *Note: `frontend/src/components/Drafts.jsx` still contains a legacy `localhost:5678/webhook/meeting-logic` call.*

### D. Workspace & Environment Cleanup
- Removed obsolete root clutter: `testing files/`, `scratch/`, `__pycache__/`, `.pytest_cache/`, `n8n/Copy of workflows/`, duplicate `n8n/*.json`, `.coverage`, `requests.log`, `sent_history.json`, `simulation_db.json`, `System_Readiness_Report.txt`, `testing_and_fixes_log.txt`, `updates_diary.md`, `CONTINUATION_MAP.md`, `PROJECT_ANALYSIS_REPORT.md`, `start_project.bat`.
- Cleaned `.gemini` always-injected overhead: removed `Uncodixfy.md` global rule, disabled unused plugins (`android-cli-plugin`, `chrome-devtools-plugin`, `firebase`, `modern-web-guidance-plugin`), kept `ponytail`, and reinstalled `design-taste-frontend`, `hallmark`, `impeccable`, `untangle-codebase`.

---

## 3. What Is Left / Open Gates

1. **Fix `009_notification_channels.sql` role grants & Step 5/6 (`maileo_app` RLS live checks):** Resolve the 3 `permission denied` errors on `alerts`, `contact_methods`, `alert_deliveries` and run Spec 04/05 live checks + Step 7 memory table (`fastembed` RSS).
2. **`maileo_spec_demo_mode_and_llm_gateway.md` (Not implemented yet — pre-build gates open):**
   - **D1:** Dedicated demo Gmail, Slack workspace, Jira site/project.
   - **D4:** Outbound allowlist destinations + operator-approval backstop confirmation.
   - **D5:** Multi-provider LLM gateway priority order (Groq → Gemini/AI Studio → Mistral → OpenRouter) and `freelm` vs extending `app/ai/client.py`.
   - **`.env`:** Neon Postgres connection string + LLM provider API keys.
3. **Existing Operator Gates:** STOP D (`platform_terms_review.md`), STOP E (`content_columns.md`), external OAuth/webhook credentials, Twilio console check, Groq data-controls check, GitHub Student Pack, Cloudflare, GCP VM price screenshot.
