# MAILEO — COMPREHENSIVE MASTER HANDOFF DOCUMENT

**Last Updated:** 2026-12-21  
**Branch:** `audit/full-2026-12-09`  
**Repository Root:** `c:\Users\123ta\Projects\AI-Email-Solution`  
**Governing Rules:** [docs/AGENT_RULES.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/docs/AGENT_RULES.md)  
**Verification Ledger:** [docs/verification/STATUS.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/docs/verification/STATUS.md)  

> **How to use this handoff in a new session:** Read this document alongside `docs/AGENT_RULES.md` and `docs/verification/STATUS.md`. Section 23 captures all work completed through **2026-12-21** (the 19-phase audit, functional/UI fixes, remediation pass, Docker re-verification, final bugfix sweep, and 3 `/ponytail-audit` passes). Never mark any item **Verified** without pasted raw evidence, never invent numbers or file paths, and never log, print, commit, or echo secrets from `.env` or `deploy/.env.prod`.

---

## 1. Standing Rules & Core Engineering Principles

All work in this repository is governed by [docs/AGENT_RULES.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/docs/AGENT_RULES.md):

1. **Scope Control:** Execute only what the operator's current message explicitly asks. Never start another spec, phase, or feature unprompted, and never remove or retire a component without explicit operator approval.
2. **STOP Gates & Operator-Only Decisions:** Stop and wait at every `STOP` marker. Operator-only decisions include: Slack context mode (`transient` vs `stored`), embedder choice, keeping vs removing n8n, server size and region, domain name, platform terms interpretation, notification levels/ladders/caps/channels, and any legal or compliance conclusion. Record operator decisions by quoting their words and date.
3. **Honest Reporting & Five-Way Vocabulary:**
   - Every report begins with a **Never run** section listing anything not executed for real and why.
   - Use only the five approved statuses: **Verified**, **Implemented but unverified**, **Not implemented**, **Blocked on operator**, **Deviation**.
   - **Verified** requires pasted raw output from a real run in the same report; file references and test names alone are pointers, not evidence.
   - Tests using mocks or stand-ins prove behavior only against the stand-in.
4. **Real Services Only in App Code:**
   - Never substitute fake/in-memory Redis, Postgres, queues, or providers in application paths. Fakes are allowed only inside explicit test fixtures.
   - If a real service (e.g., Docker Desktop, Redis, Neon) is unavailable, stop that step and report the block plainly.
   - Safety-critical Redis dependencies (locks, OAuth state, idempotency, security rate limits, LLM quota cooldowns) must fail closed when Redis is unreachable; caches may fail open.
5. **Security & Privacy (Always):**
   - Never log, print, commit, or return in API responses: tokens, secrets, API keys, passwords, phone numbers, email/message bodies, prompts, or completions.
   - Content resides only in Postgres (encrypted per project format); Redis and Celery task arguments carry identifiers only.
   - Every tenant table requires `organization_id`, Row-Level Security (RLS) + matrix entry, a registered deleter in `REGISTERED_TENANT_DELETERS`, and audit entries.
   - Every route must be registered in `ROUTE_POLICY` (`backend/app/routes_policy.py`), verified by `test_guard_route_policy_completeness`.

---

## 2. Operator Decisions & Sign-Off Log

Every major architectural and operational decision has been explicitly ratified by the operator:

| Gate / Decision | Date | Operator Ruling & Exact Scope |
| :--- | :--- | :--- |
| **STOP A** | Prior pass | Removed fake Redis and unsafe fallbacks in application paths. |
| **STOP B (n8n Option B)** | 2026-11-25 | Strip n8n out of runtime and use `DirectExecutor` exclusively, saving ~550 MB RAM for a 1 GB VM. Retain `N8nExecutor` and `EXECUTOR_BACKEND` for 1 release per Spec 07 E3. |
| **STOP C (Embedder)** | 2026-11-25 | Free local ONNX FastEmbed (`BAAI/bge-small-en-v1.5`, 384 dimensions, MIT License). Migration `010` applied; `context_chunks.embedding` converted to `vector(384)`. |
| **STOP D (Platform Terms)** | 2026-12-03 | Operator: *"I agree with platform terms"* — Slack context mode set to `transient`; Jira set to `stored`; Gmail set to `stored` (private per-user). |
| **STOP E (Content Columns)** | 2026-12-03 | Operator: *"also content cloumns as well"* — Ratified `docs/security/content_columns.md` and marker sweep (0 leaks across 153 columns in 35 tables). |
| **Demo-Mode D1** | 2026-12-03 | Dedicated demo accounts provisioned in `.env`: Gmail (`tcjexample@gmail.com` + app password), Demo Slack workspace/bot/channel (`DEMO_SLACK_*`), Demo Jira site/project (`https://tcjexample.atlassian.net`, `DEMO_JIRA_*`). |
| **Demo-Mode D2 / D3** | Spec confirmed | D2: Session-ID isolation (`demo_sessions`) rather than single-visitor lock. D3: External **Neon Serverless Postgres** (`pgvector`) replaces self-hosted Postgres on the VM. |
| **Demo-Mode D4** | 2026-12-03 | Operator accepted proposed outbound safety: allowlist (`demo_outbound_allowlist`) as primary redirect control + operator-approval queue backstop. |
| **Demo-Mode D5** | 2026-12-03 | Operator accepted proposed LLM priority list (`Groq -> Google Gemini / AI Studio -> Mistral -> OpenRouter`), using our own `httpx`-based `LLMGateway` (skipping `freelm` PyPI package). Note: Mistral was later removed from active routing after live `HTTP 402` billing error. |
| **Demo STOP D** | 2026-12-03 | Operator: *"yes move ahead."* |
| **Sweeper Threshold** | 2026-12-04 | Operator: *"1) keep it 10 if you recommend it to me."* — `STUCK_DISPATCH_MINUTES=10` retained in `.env`; `test_14_worker_kill_sweeper_mark_unknown` updated to read `STUCK_DISPATCH_MINUTES + 1`. |
| **Demo Path Reconciliation** | 2026-12-04 | Operator: *"2) Approve if you think keeping /demo/* (demo_sessions) as the single canonical path is the best option right now then yes we can do it."* — Legacy `/api/v1/demo/*` unmounted from `main.py`. |
| **STOP FIX (Step 4R)** | 2026-12-04 | Operator confirmed `docs/verification/step4r_live_evidence_2026-12-04.md` and cleared continuation. |
| **VM Sizing (`Spec 06 STOP 1`)** | 2026-12-05 | Operator: *"for the VM's choice I will choose e2 micro as it is free and our project can run on it."* — Finalized **`e2-micro` (1 GB RAM, GCP Always Free)** in [docs/ops/sizing_decision.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/docs/ops/sizing_decision.md). |
| **Gemini Timeout** | 2026-12-05 | Operator: *"I am ok to make 20 secs to 8 secs for Gemini's timeout."* — Applied `8.0s` timeout for Gemini in [backend/app/ai/gateway.py](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/app/ai/gateway.py). |

---

## 3. Infrastructure, Deployment & Resource Profile

### 3.1 External Managed Database — Neon Postgres
- **Provider:** Neon Serverless Postgres (`PostgreSQL 18.7`, `pgvector 0.8.7`).
- **Connection Strings:**
  - Root `.env`: `NEON_DATABASE_URL` holds the Neon connection string (`sslmode=require&channel_binding=require`).
  - Production `deploy/.env.prod`: `DATABASE_URL`, `SYSTEM_DATABASE_URL`, and `MIGRATION_DATABASE_URL` all point to `NEON_DATABASE_URL`.
  - Template `deploy/.env.prod.example`: Updated to Neon placeholders (`postgresql://<neon-user>:<neon-password>@<neon-host>/neondb?sslmode=require`).
- **Schema Compatibility Fixes Applied for Neon:**
  - Neon's `neondb_owner` is `neon_superuser`, not PostgreSQL `SUPERUSER`.
  - Updated [backend/migrations/007_hardening_security_and_rls.sql](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/migrations/007_hardening_security_and_rls.sql): changed `CREATE ROLE maileo_owner ... SUPERUSER` to `NOSUPERUSER` and replaced hardcoded `GRANT CONNECT ON DATABASE email_intelligence` with `EXECUTE format('GRANT CONNECT ON DATABASE %I TO maileo_app, maileo_system', current_database())`.
  - Updated [backend/migrations/009_notification_channels.sql](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/migrations/009_notification_channels.sql): added explicit `GRANT SELECT, INSERT, UPDATE, DELETE` for `maileo_system` on all 7 notification tables (`contact_methods`, `notification_prefs`, `escalation_policies`, `alerts`, `alert_deliveries`, `alert_daily_counters`, `channel_provider_state`), because `007` ran before `009`.

### 3.2 Production Docker Compose (`deploy/docker-compose.prod.yml`)
- **Local Postgres Removed:** Removed the `postgres:` service, `postgres_data:` volume, all `depends_on: postgres` blocks, and a leftover duplicate `mem_limit: 300m` line.
- **Active Services in `deploy/docker-compose.prod.yml`:**
  1. `maileo_caddy` (`caddy:2.8-alpine`): Reverse proxy binding host ports `80` and `443` via `deploy/Caddyfile`. **Important:** `docker compose` interpolates `${DOMAIN}` from the shell or root `.env` (not `deploy/.env.prod`). When bringing up `deploy/docker-compose.prod.yml` locally, set `$env:DOMAIN='localhost'` in PowerShell before `docker compose -f deploy/docker-compose.prod.yml up -d`, otherwise `maileo_caddy` enters a restart loop.
  2. `maileo_backend` (`ai-email-solution-backend:latest`, **893 MB**): FastAPI API server (`uvicorn app.main:app`). Healthcheck hits `GET /health/ready` (`200 {'status': 'ok'}`).
  3. `maileo_worker` (`ai-email-solution-worker:latest` or `BACKEND_IMAGE`): Celery worker running with production flags:
     `-l info -Q critical,actions,pipeline,ingest,maintenance --concurrency=1 --prefetch-multiplier=1 --max-tasks-per-child=50 --max-memory-per-child=380000 --time-limit=600 --soft-time-limit=540`.
  4. `maileo_beat`: Celery Beat periodic scheduler (`tick_gmail_polls`, `sweep_stuck_work`, `worker_heartbeat`).
  5. `maileo_redis` (`redis:7-alpine`): AOF persistence enabled, `maxmemory 150mb`, `noeviction` policy via `deploy/redis.conf`. Internal Docker network `deploy_maileo_internal` only (no public port exposure in prod).

### 3.3 Dev Docker Compose (`docker-compose.yml`) & `backend/Dockerfile`
- **`backend/Dockerfile` & `backend/.dockerignore`:**
  - Uses `ARG BAKE_EMBEDDER=false` and `ENV FASTEMBED_CACHE_PATH=/app/.fastembed_cache`.
  - When `BAKE_EMBEDDER=true` (worker image), `RUN` downloads `BAAI/bge-small-en-v1.5` at image build time so **zero network calls** happen at runtime (`docker run --rm --network none ai-email-solution-worker ...` verified `OFFLINE_OK`).
  - When `BAKE_EMBEDDER=false` (backend image), `.fastembed_cache` is skipped and ignored via `backend/.dockerignore`, reducing `ai-email-solution-backend:latest` from **1.02 GB → 893 MB** (~127 MB saved).
  - `--max-memory-per-child=380000` (380 MB) in `docker-compose.yml` was tuned above the worker's measured under-load RSS (`293.7 MiB`) so Celery does not respawn the worker child process after every embedding task.

### 3.4 Measured Memory Profile (Step 7 & Clean Combined Load)
Captured via `docker stats --no-stream` while firing external HTTP requests (`/health/ready`, `/`) from the host and simultaneously running `fastembed` embedding inside `worker-1` (without `pytest` running inside `backend-1`):

| Service | Idle RSS | Clean Combined-Load RSS | Image Size | Notes |
| :--- | :---: | :---: | :---: | :--- |
| `ai-email-solution-worker-1` | `220.3 MiB` | `239.0 MiB` (peak `293.7 MiB`) | `1.02 GB` | Loads `BAAI/bge-small-en-v1.5` ONNX model; cold-load `20.98s` if uncached, instant when baked. |
| `ai-email-solution-backend-1` | `143.2 MiB` | `145.6 MiB` | `893 MB` | FastAPI + Uvicorn; never loads `fastembed`. |
| `ai-email-solution-beat-1` | `145.5 MiB` | `145.8 MiB` | `892 MB` | Celery Beat scheduler. |
| `ai-email-solution-redis-1` | `12.1 MiB` | `12.08 MiB` | `redis:7-alpine` | Broker, locks, rate limits, LLM quota & allowlist cache. |
| **Total VM-local (Neon external)** | **`521.1 MiB`** | **`542.48 MiB`** (peak `~597 MiB`) | — | Fits **`e2-micro` (1 GB RAM, Always Free)** with ~230–280 MiB headroom after ~150–200 MiB Linux OS overhead (with swap recommended). |

---

## 4. Database Schema, Migrations & Security Model

### 4.1 Migrations (`backend/migrations/`)
All SQL migrations `001` through `012` have been applied to Neon Postgres:
- **Base tables:** `backend/app/init_db.py` + SQLAlchemy models (`email_actions`, `draft_replies`, `knowledge_base`, etc.).
- `001_multi_tenancy_foundation.sql`: `organizations`, `users`, `organization_id` tenant foreign keys.
- `002_identity_amendments.sql` & `002_provisioned_workflows.sql`: identity hardening, `signup_requests`, `refresh_tokens`, `provisioned_workflows` (commented `DEPRECATED (Spec 07 Option B): n8n removed; retained for 1 release per E3`).
- `003_connections_and_actions.sql`: `platform_connections`, `gmail_sync_state`, `ingested_messages`, `action_requests`, `credential_provisioning_log`.
- `004_async_job_queue.sql`: `task_failures`, queue tracking columns on `ingested_messages` and `action_requests`.
- `005_llm_reliability_and_usage.sql`: `llm_usage` table (`llm_usage_outcome_check` enforces `outcome IN ('ok', 'error', 'fallback', 'skipped')`).
- `006_context_store_and_retrieval.sql`: `context_sources`, `context_documents`, `context_chunks`, `context_links`, `context_inbox`, `context_daily_counters`, `user_context_settings`, `webhook_endpoints`.
- `007_hardening_security_and_rls.sql`: Creates `maileo_app` (`NOSUPERUSER NOBYPASSRLS`), `maileo_system` (`NOSUPERUSER BYPASSRLS`), `maileo_owner` (`NOSUPERUSER`), `audit_log` (append-only), `system_settings`, and enables `FORCE ROW LEVEL SECURITY` on tenant tables via `current_setting('app.current_org_id', true)::uuid`.
- `008_google_consent_ledger.sql`: Google OAuth consent/scope ledger.
- `009_notification_channels.sql`: `contact_methods`, `notification_prefs`, `escalation_policies`, `alerts`, `alert_deliveries`, `alert_daily_counters`, `channel_provider_state` (`android_gateway` seeded `enabled=false`), plus `maileo_app` and `maileo_system` grants.
- `010_pgvector_fastembed_384.sql`: Converts `context_chunks.embedding` to `vector(384)`.
- `011_demo_mode_and_llm_gateway.sql`: Creates `demo_sessions`, `demo_items`, `llm_call_log`.
- `012_demo_impl_detail.sql`: Extends `demo_sessions` (`id`, `session_token`, `organization_id`, `status`), creates & seeds `demo_outbound_allowlist` (`email`, `slack`, `jira`), adds `demo_session_id` + partial indexes to `ingested_messages`, `email_actions`, `draft_replies`, `action_requests`, and extends `llm_usage` (`provider`, `model`, `demo_session_id`, `outcome`, `latency_ms`).
- **Neon RLS & Deleter Registry:** `demo_sessions` has `ENABLE/FORCE ROW LEVEL SECURITY` (`demo_sessions_tenant_isolation` policy) on Neon and is registered in `REGISTERED_TENANT_DELETERS` in [backend/app/retention/service.py](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/app/retention/service.py).

---

## 5. Backend Codebase & Modified/New Modules

### 5.1 Entry Point, Lifecycle, & Route Policy
- [backend/app/main.py](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/app/main.py):
  - Migrated `@app.on_event("startup"|"shutdown")` to `@asynccontextmanager async def lifespan(app: FastAPI)` (eliminating FastAPI deprecation warnings).
  - Mounts routers: `monitor_router`, `auth_router`, `admin_router`, `connections_router`, `actions_router`, `context_router`, `webhook_router`, `audit_router`, `retention_router`, `notifications_router`, and **`demo_spec_router`** (`/demo/*`). Legacy `demo_router` (`/api/v1/demo/*`) was unmounted.
  - Added `POST /api/v1/meetings/lifecycle` protected by `Depends(get_current_user)` updating `email_actions.status` to `meeting_{confirm|cancel|reschedule}` scoped to `current_user["organization_id"]`.
  - Health probes: `GET /` / `GET /health` (liveness) and `GET /health/ready` (checks Postgres + Redis, returns `503` if degraded).
- [backend/app/routes_policy.py](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/app/routes_policy.py):
  - Registers every route (`public`, `authenticated`, `org_scoped`, `admin_superadmin`, `webhook`), including `/demo/session`, `/demo/{session_token}/simulate-inbound`, `/demo/{session_token}/activity`, `/demo/{session_token}/outbound`, and `/api/v1/meetings/lifecycle`.

### 5.2 Demo-Mode Isolation & Outbound Allowlist
- [backend/app/demo_routes.py](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/app/demo_routes.py):
  - `POST /demo/session`: Purges expired `demo_sessions` (`status = 'purged'` where `expires_at <= now()`), creates a new `demo_sessions` row with `DEMO_SESSION_TTL_MINUTES` (default `120`), returns `{session_id, session_token, expires_at}`.
  - `POST /demo/{session_token}/simulate-inbound`: Inserts into `ingested_messages` tagged with `demo_session_id` and enqueues `process_email.delay(item_id, org_id)`.
  - `GET /demo/{session_token}/activity`: Returns `inbound` (`ingested_messages`), `drafts` (`draft_replies`), and `actions` (`action_requests`) filtered strictly to `demo_session_id`.
  - `POST /demo/{session_token}/outbound`: Checks `check_demo_outbound_allowlist`, records `action_requests` (`succeeded`, `pending`, or `redirected`) tagged with `demo_session_id`.
  - `check_demo_outbound_allowlist(conn, channel, target)`: Reads `demo_outbound_allowlist` with a **60-second Redis cache** (`demo:allowlist:{channel}`), opening `_get_db()` only on cache miss when `conn is None`.
  - `decide_demo_approval` (legacy handler) is protected with `Depends(require_superadmin)`.

### 5.3 Multi-Provider LLM Gateway (`backend/app/ai/gateway.py`)
- **`LLMGateway` class (`complete(session_id, messages, system_prompt, tools, response_schema)`):**
  - **Priority Order (active):**
    1. `groq`: `qwen/qwen3.8-27b` (`GROQ_API_KEY`, `rpm=30`, `rpd=14400`, `max_context_tokens=8192`)
    2. `gemini`: `gemini-flash-latest` (`GEMINI_API_KEY`, `rpm=15`, `rpd=1500`, `max_context_tokens=32768`, **`timeout=8.0s`**)
    3. `openrouter`: `openrouter/free` (`OPENROUTER_API_KEY`, `rpm=20`, `rpd=200`, `max_context_tokens=8192`)
    *(Note: `mistral` was removed from `PROVIDER_CONFIGS` after live `HTTP 402` billing/payment error.)*
  - **Redis Keys:**
    - `llm_quota:{provider}:{model}:rpm` (60s TTL)
    - `llm_quota:{provider}:{model}:rpd` (86400s TTL)
    - `llm_quota:{provider}:{model}:tpd` (86400s TTL)
    - `llm_quota:{provider}:{model}:cooldown_until` (set on HTTP 429)
    - `demo_session:{id}:last_provider` (sticky provider preference matching session TTL)
  - **Usage Logging:** `_log_call` writes to `llm_usage` with `task='demo_gateway'`, `outcome='ok'` (matching `llm_usage_outcome_check`), `error`, `rate_limited`, `latency_ms`, `prompt_tokens`, `completion_tokens`, `demo_session_id`, `organization_id`, `degraded=false`.
  - **Failover Behavior:** Raises `LLMAllProvidersExhaustedError` if all providers are in cooldown or over quota.

### 5.4 Ingestion, Dispatch & `DirectExecutor`
- [backend/app/dispatch/executor.py](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/app/dispatch/executor.py):
  - `DirectExecutor` supports all 6 wave-1 actions: Gmail (`send_email`), Calendar (`freebusy_query`, `create_event`), Slack (`post_message`), Jira (`create_issue`, `add_comment`).
  - `_base_urls()` uses `(os.getenv("GMAIL_API_BASE_URL") or "https://gmail.googleapis.com").rstrip("/")` (same fix in [backend/app/ingestion/gmail_poller.py](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/app/ingestion/gmail_poller.py)) so empty `GMAIL_API_BASE_URL=""` falls back cleanly.
  - **Allowlist Guard in `DirectExecutor.execute`:** When `req.demo_session_id` is set or `DEMO_ALLOWLIST_ENFORCED=true`, checks `check_demo_outbound_allowlist(None, ...)` **before** resolving tokens or making any HTTP call. If disallowed, logs `DEMO_ALLOWLIST_INTERCEPTED` and returns `RawPlatformResponse(request_id=req.request_id, platform_status=200, platform_headers={"X-Demo-Allowlist": "redirected"}, platform_body={"status": "redirected", ...})`.
- [backend/app/ingestion/gmail_poller.py](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/app/ingestion/gmail_poller.py):
  - Includes `_extract_attachment_summaries` (PDF text extraction via `pypdf` + image metadata summaries) wired into `backend/app/queue/tasks/pipeline.py`.
- [backend/app/cli.py](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/app/cli.py):
  - `python -m app.cli context eval`: Context retrieval Recall@5 & zero-leakage harness.
  - `python -m app.cli context reembed`: Re-embeds chunks using `BAAI/bge-small-en-v1.5` (run inside `worker-1`).
  - `python -m app.cli n8n cleanup-all`: Updated `'removed'` → `'retired'` to satisfy `provisioned_workflows_status_check`.

### 5.5 Notification Channels & Queue Workers
- **Queue Priority Order (`backend/app/queue/celery_app.py`):** `critical > actions > pipeline > ingest > maintenance`.
- **Maintenance Tasks (`backend/app/queue/tasks/maintenance.py`):**
  - `tick_gmail_polls`: Atomic claim via `SKIP LOCKED`.
  - `sweep_stuck_work`: Marks `action_requests` in `dispatched` older than `STUCK_DISPATCH_MINUTES` (`10` in `.env`) as `outcome_unknown` (`OUTCOME_UNKNOWN`), re-enqueues stale `pending`/`queued` items.
  - `worker_heartbeat`: 90s Redis TTL liveness beacon.
- **Notifications (`backend/app/notifications/`):** Ladder engine, quiet hours, critical bypass, daily caps, adapters for `telegram.py`, `webpush.py`, `twilio.py`, and `android_gateway.py` (disabled).

### 5.6 Complete `backend/app/` Module Map
- **Top-level:** `admin_routes.py`, `agent_state.py`, `audit.py`, `auth.py`, `auth_routes.py`, `cli.py`, `contract.py`, `credential_broker.py`, `database.py`, `demo_routes.py`, `dispatcher.py`, `graph.py`, `idempotency.py`, `init_db.py`, `logging_config.py`, `main.py`, `middleware.py`, `ratelimit.py`, `registry_loader.py`, `routes_policy.py`, `seed_dashboard.py`, `vision_parser.py`.
- **Subpackages:** `ai/` (`client.py`, `gateway.py`, `redaction.py`, `schemas.py`), `broker/` (`encryption.py`, `locks.py`, `state_store.py`, `token_broker.py`), `connections/` (`resolver.py`), `context/` (`chunking.py`, `embedder.py`, `retrieval.py`, `routes.py`, `service.py`), `dispatch/` (`adf.py`, `builders.py`, `classifiers.py`, `dispatcher.py`, `executor.py`, `models.py`), `ingestion/` (`gmail_poller.py`, `service.py`), `n8n/` (`client.py`, `templates.py` — E3 fallback), `nodes/` (`classifier_agent.py`, `identity_agent.py`, `planner_agent.py`, `researcher_agent.py`), `notifications/` (`models.py`, `service.py`, `tasks.py`, `adapters/`), `queue/` (`async_bridge.py`, `base.py`, `cache.py`, `celery_app.py`, `fairness.py`, `ratelimit.py`, `signals.py`, `tasks/`), `retention/` (`routes.py`, `service.py`), `routers/` (`actions.py`, `connections.py`, `monitor.py`, `notifications.py`), `scheduling/` (`slots.py`).

---

## 6. Frontend Architecture (`frontend/src/`)

- **Design System (`frontend/src/index.css`):** Pearl (light) / Obsidian (dark) CSS tokens (`--bg: #f8f9fa`, `--surface: #ffffff`, `--surface2: #f1f3f5`, `--border: #e9ecef`, `--text: #0f172a`, `--text-2: #64748b`, `--primary: #3A8F4A`, `--primary-bg: #ebf5ed`, font `Montserrat`).
- **Key Components (`frontend/src/components/`):**
  - [DemoSandbox.jsx](file:///c:/Users/123ta/Projects/AI-Email-Solution/frontend/src/components/DemoSandbox.jsx) (mounted at `/demo` in [App.jsx](file:///c:/Users/123ta/Projects/AI-Email-Solution/frontend/src/App.jsx)): Public demo UI calling `/demo/session`, `/demo/{session_token}/simulate-inbound`, `/demo/{session_token}/activity`, and `/demo/{session_token}/outbound`.
  - [Drafts.jsx](file:///c:/Users/123ta/Projects/AI-Email-Solution/frontend/src/components/Drafts.jsx): `handleMeetingAction` calls `${API_BASE}/api/v1/meetings/lifecycle` (legacy `localhost:5678/webhook/meeting-logic` removed).
  - [AdminConsole.jsx](file:///c:/Users/123ta/Projects/AI-Email-Solution/frontend/src/components/AdminConsole.jsx): Superadmin console (n8n references removed).
  - Other components: `AutomatedEmailHome.jsx`, `Analytics.jsx`, `AssistantWidget.jsx`, `CommandCenter.jsx`, `ConnectionsPage.jsx`, `ContextMemory.jsx`, `Dashboard.jsx`, `EscalationMonitor.jsx`, `IntelligenceFeed.jsx`, `Login.jsx`, `NotificationSettings.jsx`, `PendingApproval.jsx`, `PersonalSpace.jsx`, `Privacy.jsx`, `ProtectedRoute.jsx`, `ScrollAnimation.jsx`, `Sidebar.jsx`, `Suspended.jsx`, `Terms.jsx`, `ThemeContext.jsx`, `VisionArchive.jsx`, `VisionArchive_Enhanced.jsx`.
- **Build Verification:** `npm run build` in `frontend/` passed (`✓ built in 2.33s`, `dist/assets/index-CkjpYfdB.js`).

---

## 7. Verification Evidence Summary (What Is Proven vs. Pending)

### 7.1 Verified Live & Automated Checks
1. **Step 4R Live Queue Scenarios (R1–R10):** Executed via `scripts/run_step4r_scenarios.py` (`EXIT=0`), raw evidence saved in [docs/verification/step4r_live_evidence_2026-12-04.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/docs/verification/step4r_live_evidence_2026-12-04.md).
2. **Full Pytest Suite in Container (`backend-1`):** `131 passed, 3 skipped` (zero failures). Spec 05 hardening & RLS against Neon: `18 passed`. Post-audit targeted run in `maileo_backend`: `28 passed, 3 deselected`.
3. **Step 5 Embedder & Retrieval:**
   - `docker exec ai-email-solution-worker-1 python -m app.cli context reembed` → `49/49` chunks updated (`BAAI/bge-small-en-v1.5`, `vector(384)`).
   - `python -m app.cli context eval` → `Recall@5: 93.3% (14/15)`, `Privacy Leakage Violations: 0`, `Latency p50: 29.8ms`, `p95: 36.3ms`.
   - 20,000-chunk RLS-filtered similarity search (`EXPLAIN ANALYZE` with `idx_ctx_chunks_filter`): **`22.962 ms`**.
   - Offline container test (`docker run --rm --network none ai-email-solution-worker ...`): **`OFFLINE_OK`**.
4. **Spec 06 Production Compose & Drills (`deploy/docker-compose.prod.yml`):**
   - `maileo_backend` (`healthy`, `/health/ready` → `200 {'status': 'ok'}`), `maileo_worker`, `maileo_beat`, `maileo_redis` (`healthy`) running against Neon with **no `postgres` container**.
   - Real `pg_dump` backup/restore drill passed (`1 | maileo-drill-ok` restored cleanly).
   - Real rollback drill passed (broken release crashed → rolled back to `ai-email-solution-backend:known-good`).
   - Full 5-stage stub walkthrough (`poll -> classify -> draft -> approve -> dispatch`) on `maileo_backend` + `maileo_worker` + Neon + stub `8088`: `1_POLL: {'status': 'ok', 'ingested': 1}` → `2_CLASSIFY: Notification / notify` → `3_DRAFT: 200 (id=185)` → `4_APPROVE_202: 202 queued` → `5_DISPATCH: succeeded`.
5. **Demo-Mode, `DirectExecutor` Allowlist & `LLMGateway`:**
   - `DirectExecutor` allowlist intercepted `stranger@example.com` (`DEMO_ALLOWLIST_INTERCEPTED`, `Provider HTTP client called?: False`).
   - Real Gmail SMTP send to `tcjexample@gmail.com` delivered (`250 2.0.0 OK ... - gsmtp`).
   - T6 `LLMGateway` forced failover (`groq` quota driven over limit → `gemini` 8.0s timeout → `openrouter/free` `'ok'`) persisted all rows in `llm_usage`.
6. **Phase G Partial Live Integrations (`2026-12-08`):**
   - **Slack (`C3`):** `chat.postMessage` → `200 True` (`ts: 1796736243.479339`) using `DEMO_SLACK_BOT_TOKEN`.
   - **Jira (`D3`, `D4`):** `create_issue` (`SCRUM-3`, `MAIL-1`) + `add_comment` (`10001`) → `201`.
   - **Android Gateway (`E3`):** `('android_gateway', False, 'normal')`.
   - **Groq Baseline (`G3`):** `qwen/qwen3.8-27b` → `status=200`, `latency_ms=1610`.

---

## 8. Remaining Work (Phase G & Pre-Deploy Checklist)

All remaining live integration items live in [new_plan/maileo_spec_phase_g_live_integration_testing.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/new_plan/maileo_spec_phase_g_live_integration_testing.md) and are **Blocked on operator** until `.env` credentials are populated:

1. **Google OAuth & Calendar (`Part B: B1–B2`):**
   - Operator is creating the Google Cloud Console OAuth Client ID (`Web application`, origins `http://localhost:5173` / `http://127.0.0.1:5173`, redirect URIs `http://localhost:8000/api/v1/oauth/callback/google` / `http://127.0.0.1:8000/api/v1/oauth/callback/google`) and putting `GOOGLE_CLIENT_ID` & `GOOGLE_CLIENT_SECRET` into `.env`.
   - Once set: verify live OAuth connect, encrypted token storage, token refresh, and live Calendar `freebusy_query` + `create_event`.
2. **Slack OAuth & Webhook Signature (`Part C: C1, C4, C5, C6`):**
   - Needs `SLACK_CLIENT_ID`, `SLACK_CLIENT_SECRET`, `SLACK_SIGNING_SECRET` in `.env`.
   - Verify multi-tenant OAuth connect, inbound Slack event ingestion, valid vs invalid webhook signature rejection, `transient` storage mode, and escalation notifications.
3. **Jira OAuth & Webhooks (`Part D: D1, D2, D5, D6`):**
   - Needs `JIRA_CLIENT_ID`, `JIRA_CLIENT_SECRET` in `.env`.
   - Verify multi-tenant OAuth connect, Jira webhook ingestion/signature, and `stored` encrypted persistence under RLS.
4. **Telegram & Web Push (`Part E: E1, E2, E4`):**
   - Needs `TELEGRAM_BOT_TOKEN`, `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY` in `.env`.
   - Verify live Telegram delivery, Web Push browser delivery, and quiet-hours suppression vs critical bypass.
5. **Twilio (`Part F: F1–F3`):**
   - Needs operator Twilio console verification + `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN` in `.env`.
6. **Cross-Cutting (`Part G: G1, G2, G4`):**
   - Multi-tenant RLS isolation with real connected accounts, full `pytest` re-run inside rebuilt container with live creds, and final `STATUS.md` update.
7. **Image Rebuild Reminder Before Production Deploy:**
   - Rebuild `ai-email-solution-backend` (`docker compose build backend`) so the latest edits in `demo_routes.py`, `executor.py`, `main.py`, `routes_policy.py`, and `gateway.py` (which were synced to the running `maileo_backend` container via `docker cp` for verification) are baked into the image.
   - Note: `backend/app/n8n/`, `N8nExecutor`, and `n8n/` remain intentionally retained for 1 release per Spec 07 E3.

---

## 9. Key Reference & Report Index

- **Governing Docs:** `docs/AGENT_RULES.md`, `docs/verification/STATUS.md`, `docs/compliance/platform_terms_review.md`, `docs/security/content_columns.md`, `docs/security/rls_matrix.md`.
- **Ops Docs:** `docs/ops/architecture_overview.md`, `docs/ops/executor_decision.md`, `docs/ops/sizing_decision.md`, `docs/ops/go_live_checklist.md`, `docs/ops/runbook.md`.
- **Session Reports (`docs/reports/`):**
  - `demo_and_gateway_implementation_report.md`
  - `full_project_audit_report.md`
  - `fixes_and_live_reverify_report.md`
  - `dispatch_wiring_and_evidence_report.md`
  - `closeout_n8n_and_step5_report.md`
  - `step5_completion_and_trackab_report.md`
  - `step5_closeout_step7_and_spec06_report.md`
  - `db_url_fix_combined_load_and_spec06_report.md`
  - `gmail_bug_rollback_and_clean_sizing_report.md`
  - `full_suite_confirm_and_spec06_finish_report.md`
  - `prod_compose_fix_t6_closeout_report.md`
  - `verify_walkthrough_t6_and_docs_report.md`
  - `force_walkthrough_t6_final_and_docs_report.md`
  - `unblock_walkthrough_and_rebuild_status_report.md`
  - `walkthrough_and_status_final_push_report.md`
  - `walkthrough_final_completion_report.md`
  - `finish_pipeline_evidence_report.md`
  - `phase_g_live_integration_report.md`

---

## 10. Detailed Database Schema & Role Security Model

### 10.1 PostgreSQL Roles & Privileges
1. **`maileo_app` (`NOSUPERUSER NOBYPASSRLS`):**
   - Used by tenant-facing API requests via `get_db_connection(org_id)` in [backend/app/database.py](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/app/database.py).
   - Every query runs inside a transaction with `SELECT set_config('app.current_org_id', <org_id>, true);`.
   - Enforces `FORCE ROW LEVEL SECURITY` on all tenant-scoped tables so cross-tenant reads/writes are impossible at the database layer even if application logic omits a `WHERE organization_id = ...` clause.
   - `REVOKE ALL` on system-only tables (`signup_requests`, `refresh_tokens`, `system_settings`, `task_failures`); `SELECT`-only on `channel_provider_state`.
2. **`maileo_system` (`NOSUPERUSER BYPASSRLS`):**
   - Used by background system workers, auth/signup flows, superadmin routes, and cross-tenant sweepers (`get_system_connection()`).
   - Granted `SELECT, INSERT, UPDATE, DELETE` on all public tables in `007_hardening_security_and_rls.sql`, plus explicit grants on the 7 notification tables in `009_notification_channels.sql` (`contact_methods`, `notification_prefs`, `escalation_policies`, `alerts`, `alert_deliveries`, `alert_daily_counters`, `channel_provider_state`).
3. **`maileo_owner` (`NOSUPERUSER`):**
   - Updated from `SUPERUSER` to `NOSUPERUSER` in `007_hardening_security_and_rls.sql` so migrations run cleanly under Neon's managed `neondb_owner` role (`neon_superuser`).

### 10.2 Table-by-Table Inventory (Migrations `001`–`012`)
1. **Multi-Tenancy & Identity (`001`, `002`):**
   - `organizations`: `id` (UUID PK), `name`, `slug`, `created_at`. RLS enabled (`id = app.current_org_id`).
   - `users`: `id` (UUID PK), `organization_id` (FK), `email`, `role` (`admin`, `member`, etc.), `status` (`active`, `suspended`, etc.), `is_superadmin` (boolean).
   - `user_profiles`: per-user preferences and profile metadata.
   - `signup_requests`: pending organization/user onboarding approvals (system-only).
   - `refresh_tokens`: hashed refresh tokens for JWT rotation (system-only).
2. **Connections, Ingestion & Actions (`002_provisioned_workflows`, `003`, `008`):**
   - `platform_connections`: `id`, `organization_id`, `user_id`, `platform` (`gmail`, `slack`, `jira`, `calendar`), `status` (`active`, etc.), encrypted OAuth tokens, `token_expires_at`, `connected_email`.
   - `gmail_sync_state`: `historyId` and polling watermark (`next_poll_at`) used by `tick_gmail_polls` (`FOR UPDATE SKIP LOCKED`).
   - `ingested_messages`: `connection_id`, `gmail_message_id`, `organization_id`, `ingested_at`, `status` (`queued`, `processing`, `done`, `failed`), `attempts`, `last_error`, `demo_session_id` (nullable UUID FK to `demo_sessions(id)`).
   - `email_actions`: `id`, `organization_id`, `sender`, `subject`, `category`, `decision`, `summary`, `scheduled_time`, `google_event_id`, `status` (including `meeting_confirm`, `meeting_cancel`, `meeting_reschedule`), `demo_session_id`.
   - `draft_replies`: `id`, `email_action_id`, `organization_id`, `recipient`, `subject`, `draft_body`, `status` (`Pending`, `send_queued`, `Executed`, `send_unknown`), `demo_session_id`.
   - `action_requests`: `id`, `organization_id`, `user_id`, `connection_id`, `capability` (`gmail`, `calendar`, `slack`, `jira`), `action` (`send_email`, `freebusy_query`, `create_event`, `post_message`, `create_issue`, `add_comment`), `request_type` (`EXECUTE`), `idempotency_key`, `status` (`pending`, `dispatched`, `succeeded`, `failed`, `outcome_unknown`, `redirected`), `dispatched_at`, `queued_at`, `next_attempt_at`, `completed_at`, `error_code`, `error_detail`, `source_email_action_id`, `demo_session_id`.
   - `provisioned_workflows`: Deprecated per Spec 07 Option B (`COMMENT ON TABLE provisioned_workflows IS 'DEPRECATED (Spec 07 Option B): n8n removed; retained for 1 release per E3'`); terminal status `'retired'` set by `n8n cleanup-all`.
   - `credential_provisioning_log`: Historical credential sync audit.
   - `google_consent_ledger` (`008`): Tracks granted Google OAuth scopes and consent timestamps.
3. **Async Queue & Dead Letters (`004`):**
   - `task_failures`: `id`, `task_name`, `task_id`, `queue`, `error_code`, `error_detail` (sanitized), `resolved_at`, `created_at`.
4. **LLM Reliability & Gateway Usage (`005`, `012`):**
   - `llm_usage`: `id` (UUID PK), `organization_id` (NOT NULL), `user_id`, `request_id`, `task` (NOT NULL, e.g. `'demo_gateway'`), `provider` (NOT NULL), `model`, `prompt_version`, `prompt_tokens`, `completion_tokens`, `latency_ms`, `outcome` (NOT NULL, `CHECK (outcome IN ('ok', 'error', 'fallback', 'skipped'))`), `error_code`, `degraded` (NOT NULL boolean), `created_at` (NOT NULL), `demo_session_id` (UUID FK).
5. **Context Store & Vector Retrieval (`006`, `010`):**
   - `context_sources`: Configured context sources per org/user.
   - `context_documents`: Document metadata (`id`, `organization_id`, `source_type`, `visibility`).
   - `context_chunks`: `id`, `organization_id`, `document_id` (NOT NULL), `source_type`, `visibility` (`org` | `private`), `chunk_index`, `content_enc` (Fernet-encrypted text), `embedding` (`vector(384)` via pgvector `0.8.7`), `embedding_model` (`'BAAI/bge-small-en-v1.5'`). Indexed by `idx_ctx_chunks_filter`.
   - `context_links`, `context_inbox`, `context_daily_counters`, `user_context_settings`, `webhook_endpoints`: Supporting retrieval, daily limits, and dynamic Jira/Slack webhook endpoints.
6. **Hardening & Audit (`007`):**
   - `audit_log`: Append-only audit trail (`REVOKE UPDATE, DELETE, TRUNCATE` from `maileo_app, maileo_system`).
   - `system_settings`: Global runtime settings.
7. **Notification Channels & Escalation (`009`):**
   - `contact_methods`: Encrypted phone/Telegram/WebPush targets (`value_enc`, `value_hash`).
   - `notification_prefs`: Timezone, `quiet_start`, `quiet_end`, `critical_bypasses_quiet`, `max_sms_per_day`, `max_calls_per_day`.
   - `escalation_policies`: Per-org JSONB escalation steps by level (`low`, `medium`, `high`, `critical`).
   - `alerts`: Deduplicated alerts (`dedupe_key`, `status` = `open|acknowledged|exhausted|cancelled`).
   - `alert_deliveries`: Per-step, per-channel delivery state (`queued|sent|delivered|failed|blocked|outcome_unknown|skipped`).
   - `alert_daily_counters`: Per-user daily SMS/voice caps.
   - `channel_provider_state`: Global enable/disable flags (`telegram`: enabled, `webpush`: enabled, `twilio_sms`: disabled, `twilio_voice`: disabled, `android_gateway`: disabled).
8. **Demo Mode (`011`, `012`):**
   - `demo_sessions`: `id` (UUID unique), `demo_session_id` (PK), `session_token` (unique), `organization_id` (FK), `created_at`, `last_active_at`, `expires_at` (`now() + 2 hours`), `status` (`active|expired|purged`), `sticky_provider`. RLS enabled (`demo_sessions_tenant_isolation`) + registered in `REGISTERED_TENANT_DELETERS`.
   - `demo_outbound_allowlist`: `id`, `channel` (`email|slack|jira`), `target`, `label`, `created_at`. Seeded with `tcjexample@gmail.com` (`email`), `DEMO_SLACK_CHANNEL_ID` (`slack`), `DEMO_JIRA_PROJECT_KEY` (`jira`).
   - `demo_items`, `llm_call_log` (`011`): Legacy tables from initial Demo-Mode pass (superseded by `demo_sessions` + `ingested_messages` + `action_requests` + `llm_usage`).

---

## 11. Complete Pipeline, Worker & Executor Behavior

### 11.1 Inbound Email Polling & Attachment Extraction
1. **Scheduler (`beat`):** `tick_gmail_polls` runs periodically, atomically claiming due Gmail `platform_connections` (`next_poll_at <= now()`) with `FOR UPDATE SKIP LOCKED` so overlapping ticks never double-enqueue the same connection.
2. **Ingest (`ingest` queue):** `poll_gmail_connection` fetches history/messages from `GMAIL_API_BASE_URL` (default `https://gmail.googleapis.com`; empty string `""` falls back to default). Inserts `ingested_messages` rows (`status='queued'`) and enqueues `process_email` onto the `pipeline` queue.
3. **Pipeline (`pipeline` queue):** `process_email` fetches the message, runs `_extract_attachment_summaries` (extracts text from PDFs using `pypdf` and generates metadata summaries for image attachments), classifies the email (`category`, `decision`, `summary`) into `email_actions`, and triggers draft generation.
4. **Content-Free Queue Payloads:** Redis and Celery task arguments carry only identifiers (`connection_id`, `gmail_message_id`, `action_request_id`, `organization_id`) — never email bodies, subjects, or tokens. Verified in Step 4R R4 (14 Redis keys scanned, 0 content leaks).

### 11.2 Outbound Approval & `DirectExecutor` Dispatch
1. **Draft Creation & Approval:** `POST /drafts` creates a `draft_replies` row (`status='Pending'`). `POST /execute-draft/{draft_id}` transitions the draft to `send_queued`, inserts an `action_requests` row (`status='pending'`, unique `idempotency_key`), enqueues `dispatch_action` onto the `actions` queue, and returns **HTTP 202**.
2. **At-Most-Once Execution (`actions` queue):**
   - `dispatch_action` transitions `action_requests.status` from `pending` → `dispatched` (`dispatched_at = now()`) **before** making the HTTP call.
   - If the worker is killed mid-dispatch (`docker kill`), the row remains `dispatched` and is **never** automatically retried by Celery (`acks_late` / state check prevents duplicate sends).
   - `sweep_stuck_work` (on `maintenance` queue) marks any row stuck in `dispatched` longer than `STUCK_DISPATCH_MINUTES` (`10`) as `outcome_unknown` (`error_code='OUTCOME_UNKNOWN'`) and updates `draft_replies.status` to `send_unknown`.
3. **Demo Allowlist Interception (`DirectExecutor.execute`):**
   - Runs **before** `_resolve_base_url` and `get_valid_access_token`.
   - Activated when `req.demo_session_id` is present or `DEMO_ALLOWLIST_ENFORCED=true`.
   - Calls `check_demo_outbound_allowlist(None, channel, target)` (60s Redis cache `demo:allowlist:{channel}`, Neon fallback on cache miss).
   - If `target` is **not** in `demo_outbound_allowlist`, logs `DEMO_ALLOWLIST_INTERCEPTED` and returns `RawPlatformResponse(request_id=..., platform_status=200, platform_headers={"X-Demo-Allowlist": "redirected"}, platform_body={"status": "redirected", "requested_target": target, "effective_target": catch_all})` without calling `httpx` or fetching OAuth tokens.
4. **Wave-1 Supported Actions (`DirectExecutor`):**
   - `gmail`: `send_email`
   - `calendar`: `freebusy_query`, `create_event`
   - `slack`: `post_message`
   - `jira`: `create_issue`, `add_comment`

### 11.3 Multi-Provider `LLMGateway` Routing & Failover
1. **Sticky Session Preference:** Checks `demo_session:{session_id}:last_provider` in Redis first so a visitor's session stays on the same provider until exhausted.
2. **Quota & Cooldown Checks:** Checks `llm_quota:{provider}:{model}:cooldown_until`, `:rpm`, `:rpd`, and `:tpd` in Redis before attempting any HTTP call.
3. **Context-Window Trimming:** Trims assembled prompt text to `max_context_tokens * 3` characters before sending to the provider.
4. **Timeout & Failover Cascade:**
   - `groq` (`qwen/qwen3.8-27b`, timeout `20.0s`) →
   - `gemini` (`gemini-flash-latest`, timeout **`8.0s`**) →
   - `openrouter` (`openrouter/free`, timeout `20.0s`)
   - On HTTP `429`, marks `cooldown_until` in Redis (`retry-after` or 60s) and moves to the next provider.
   - Logs every attempted call to `llm_usage` (`outcome` = `'ok'` | `'error'` | `'rate_limited'`).

---

## 12. Chronological Fix & Verification Log (This Engagement)

1. **`009_notification_channels.sql` role grants:** Added `maileo_system` `GRANT SELECT, INSERT, UPDATE, DELETE` on all 7 notification tables; cleared `InsufficientPrivilege` failures in `test_spec_02b_notifications.py`.
2. **Neon migrations (`001`–`012`):** Updated `007_hardening_security_and_rls.sql` (`NOSUPERUSER`, `current_database()`); enabled `pgvector 0.8.7` on Neon (`PostgreSQL 18.7`); enabled RLS on `demo_sessions` and registered it in `REGISTERED_TENANT_DELETERS` (`backend/app/retention/service.py`).
3. **Step 4R Live Scenarios (R1–R10):** Executed `scripts/run_step4r_scenarios.py` against live Linux containers (`EXIT=0`), saved raw log to `docs/verification/step4r_live_evidence_2026-12-04.md`.
4. **Pytest Suite Fixes:**
   - `test_14_worker_kill_sweeper_mark_unknown` (`test_spec_03_queue.py`): Fixed hardcoded `'6 minutes'` to `STUCK_DISPATCH_MINUTES + 1` (since `.env` sets `STUCK_DISPATCH_MINUTES=10`).
   - `test_spec_05_hardening.py` & `test_spec_02b_notifications.py`: Replaced hardcoded `localhost:5432` with `urlparse` from `NEON_DATABASE_URL` / `DATABASE_URL`.
   - `test_spec_02_broker_and_n8n.py` & `test_spec_06_deployment.py`: Added clean `pytest.skip(...)` when `/n8n` or `/deploy` are not mounted inside the container.
   - `executor.py` & `gmail_poller.py`: Fixed `GMAIL_API_BASE_URL=""` empty-string override bug.
   - Full `pytest` in `backend-1`: **`131 passed, 3 skipped`** (zero failures).
5. **n8n Removal Completion:**
   - Replaced `localhost:5678/webhook/meeting-logic` in `frontend/src/components/Drafts.jsx` with `POST /api/v1/meetings/lifecycle` (`Depends(get_current_user)`).
   - Fixed `backend/app/cli.py` `n8n cleanup-all` (`'removed'` → `'retired'`), ran cleanup, and marked `provisioned_workflows` deprecated.
   - Removed `postgres:` service and duplicate `mem_limit: 300m` from `deploy/docker-compose.prod.yml`; updated `deploy/.env.prod.example` and `docs/ops/*.md` (`architecture_overview.md`, `go_live_checklist.md`, `executor_decision.md`, `sizing_decision.md`).
6. **Step 5 Embedder Adoption & Image Trim:**
   - Baked `BAAI/bge-small-en-v1.5` into `worker` image at build time (`ARG BAKE_EMBEDDER=true`), excluded `.fastembed_cache` from `backend` (`ARG BAKE_EMBEDDER=false` + `backend/.dockerignore`), dropping `ai-email-solution-backend:latest` from `1.02 GB` → **`893 MB`**.
   - Verified `worker` offline (`--network none` → `OFFLINE_OK`), `context reembed` on `worker-1` (`49/49`), `context eval` (`Recall@5: 93.3%`), and 20k-chunk RLS query (`22.962 ms`).
   - Tuned `--max-memory-per-child=380000` in `docker-compose.yml`.
7. **Spec 06 Prod Walkthrough & Audit Fixes:**
   - Fixed `llm_usage_outcome_check` violation in `gateway.py` (`"success"` → `"ok"`), removed degraded Mistral entry, set Gemini timeout to `8.0s`, and verified full T6 failover chain.
   - Added `Depends(require_superadmin)` to `decide_demo_approval`, 60s Redis cache to `check_demo_outbound_allowlist`, `platform_headers`/`platform_body` to `DirectExecutor`, FastAPI `lifespan` to `main.py`, and retired `/api/v1/demo/*` mount in favor of canonical `/demo/*` (updating `DemoSandbox.jsx` and `npm run build` → `✓ built in 2.33s`).
   - Completed 5-stage stub walkthrough (`poll -> classify -> draft -> approve -> dispatch` = `succeeded`) on `deploy/docker-compose.prod.yml` (`maileo_backend` + `maileo_worker` + Neon + stub `8088`).

---

## 13. Environment Variables Reference (`.env` & `deploy/.env.prod`)

*(Values are NEVER stored or echoed in documentation; only key names and current readiness are listed.)*

| Variable | Purpose | Current Status |
| :--- | :--- | :--- |
| `NEON_DATABASE_URL` | Neon Postgres (`18.7` + `pgvector`) DSN | **SET** |
| `DATABASE_URL`, `SYSTEM_DATABASE_URL`, `MIGRATION_DATABASE_URL` | Used by `backend`, `worker`, `beat`, and migrations (`deploy/.env.prod` points to Neon) | **SET** |
| `REDIS_URL` | `redis://redis:6379/0` inside Docker, `redis://localhost:6379/0` on host | **SET** |
| `EXECUTOR_BACKEND` | `direct` (`DirectExecutor` active) | **SET** |
| `STUCK_DISPATCH_MINUTES` | `10` (sweeper threshold, confirmed by operator) | **SET** |
| `GROQ_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY` | Multi-provider `LLMGateway` keys | **SET** |
| `DEMO_GMAIL_ADDRESS`, `DEMO_GMAIL_APP_PASSWORD` | Demo Gmail (`tcjexample@gmail.com`) | **SET** |
| `DEMO_SLACK_BOT_TOKEN`, `DEMO_SLACK_CHANNEL_ID`, `DEMO_SLACK_APP_TOKEN` | Demo Slack workspace/bot/channel | **SET** |
| `DEMO_JIRA_BASE_URL`, `DEMO_JIRA_EMAIL`, `DEMO_JIRA_API_TOKEN`, `DEMO_JIRA_PROJECT_KEY` | Demo Jira site (`tcjexample.atlassian.net`) & project | **SET** |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Multi-tenant Google OAuth (Gmail & Calendar) | **MISSING/PLACEHOLDER** |
| `SLACK_CLIENT_ID`, `SLACK_CLIENT_SECRET`, `SLACK_SIGNING_SECRET` | Multi-tenant Slack OAuth & webhook verification | **MISSING/PLACEHOLDER** |
| `JIRA_CLIENT_ID`, `JIRA_CLIENT_SECRET` | Multi-tenant Atlassian Jira OAuth | **MISSING/PLACEHOLDER** |
| `TELEGRAM_BOT_TOKEN`, `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY` | Spec 02b Telegram & Web Push notifications | **MISSING/PLACEHOLDER** |
| `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN` | Spec 02b Twilio SMS & Voice notifications | **MISSING/PLACEHOLDER** |

---

## 14. New Chat Continuation Playbook

When starting the next session (Phase G continuation):
1. **Check `.env` readiness** (boolean `SET` vs `MISSING/PLACEHOLDER` only, never print secrets) for `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `SLACK_*`, `JIRA_*`, `TELEGRAM_BOT_TOKEN`, `VAPID_*`, `TWILIO_*`.
2. **Start Docker Desktop & rebuild `backend` image** (`docker compose build backend`) so the `docker cp`-synced edits (`demo_routes.py`, `executor.py`, `main.py`, `routes_policy.py`, `gateway.py`) are baked into `ai-email-solution-backend:latest`.
3. **If bringing up `deploy/docker-compose.prod.yml` locally:** Set `$env:DOMAIN='localhost'` and `$env:BACKEND_IMAGE='ai-email-solution-backend:latest'` before `docker compose -f deploy/docker-compose.prod.yml up -d`.
4. **Execute remaining Phase G tests** in [new_plan/maileo_spec_phase_g_live_integration_testing.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/new_plan/maileo_spec_phase_g_live_integration_testing.md) for whichever credentials are now `SET` (Part B Google OAuth/Calendar, Part C Slack OAuth/webhooks, Part D Jira OAuth/webhooks, Part E Telegram/WebPush, Part F Twilio, Part G multi-tenant RLS + full `pytest` + `STATUS.md`).

---

## 15. Complete Route Policy & API Security Matrix (`backend/app/routes_policy.py`)

Every FastAPI route is classified into one of the strict security tiers enforced by `test_guard_route_policy_completeness`:

### 15.1 Public Routes (`"public"`)
- `GET /`, `GET /health`, `GET /health/ready`
- `GET /openapi.json`, `GET /docs`, `GET /docs/oauth2-redirect`, `GET /redoc`
- `POST /auth/google/login`, `GET /auth/signup/status`, `GET /api/v1/signup/status`, `POST /auth/refresh`
- `GET /api/v1/oauth/callback/{platform}` (`google`, `slack`, `jira`)
- `GET /api/v1/auth/google/url`, `GET /api/v1/auth/google/callback`, `POST /api/v1/auth/refresh`, `POST /api/v1/auth/signup-request`, `GET /api/v1/auth/signup-status`, `GET /api/v1/config/public`
- `GET /ack/{token}`, `GET /api/v1/ack/{token}` (signed notification acknowledgement tokens)
- `POST /demo/session` (creates `demo_sessions` row + purges expired sessions)
- `POST /demo/{session_token}/simulate-inbound` (inserts `ingested_messages` tagged with `demo_session_id` + enqueues `process_email`)
- `GET /demo/{session_token}/activity` (returns session-scoped `inbound`, `drafts`, `actions`)
- `POST /demo/{session_token}/outbound` (runs `check_demo_outbound_allowlist`, writes `action_requests` tagged with `demo_session_id`)

### 15.2 Authenticated Self Routes (`"authenticated_self"`)
- `GET /api/v1/users/me`, `GET /auth/me`, `POST /auth/logout`, `POST /api/v1/auth/logout`
- `GET /user-profile`, `POST /user-profile`
- `GET /api/v1/context/settings/gmail`, `PUT /api/v1/context/settings/gmail`, `DELETE /api/v1/context/settings/gmail/purge`

### 15.3 Organization-Scoped Routes (`"org_scoped"` & `"authenticated"`)
- **Drafts & Email Processing:**
  - `GET /drafts`, `POST /drafts`, `GET /drafts/{draft_id}`, `PUT /drafts/{draft_id}`, `DELETE /drafts/{draft_id}`
  - `POST /execute-draft/{draft_id}` (returns HTTP `202` + `action_request_id` after enqueuing `dispatch_action`)
  - `GET /process-email`, `POST /process-email`
  - `GET /scheduled-emails`, `PUT /email-actions/{id}/scheduling`, `PATCH /email-actions/{id}/set-time`, `PATCH /email-actions/{id}/confirm`, `PUT /email-actions/{id}/ignore`
  - `POST /api/v1/meetings/lifecycle` (`"authenticated"`, updates `email_actions.status` to `meeting_{confirm|cancel|reschedule}` scoped to `current_user["organization_id"]`)
  - `POST /chat-assistant`
- **Monitoring:** `GET /api/v1/monitor/health`, `GET /api/v1/monitor/escalations`
- **Connections & OAuth:**
  - `GET /api/v1/connections`, `GET /api/v1/connections/authorize`, `POST /api/v1/connections/{platform}/authorize`, `GET /api/v1/connections/callback`
  - `DELETE /api/v1/connections/{id}`, `PATCH /api/v1/connections/{id}`
  - `POST /api/v1/connections/{id}/disconnect`, `POST /api/v1/connections/{id}/retry-provisioning`, `POST /api/v1/connections/{id}/test`, `PUT /api/v1/connections/{id}/settings`, `POST /api/v1/connections/{id}/reconnect`
  - `GET /api/v1/connections/{id}/slack/channels`, `GET /api/v1/connections/{id}/jira/projects`
- **Actions:** `GET /api/v1/actions/{action_id}`, `POST /api/v1/actions/{id}/resolve`
- **Context Store & Deletion:**
  - `GET /api/v1/context/sources`, `POST /api/v1/context/sources`, `PATCH /api/v1/context/sources/{source_id}`, `DELETE /api/v1/context/sources/{source_id}`
  - `GET /api/v1/context/documents`, `POST /api/v1/context/documents/upload`, `POST /api/v1/context/uploads`, `GET /api/v1/context/documents/{doc_id}`, `DELETE /api/v1/context/documents/{doc_id}`
  - `POST /api/v1/context/search`
  - `POST /api/v1/org/data-deletion`, `GET /api/v1/org/data-deletion/{job_id}`

### 15.4 Superadmin Routes (`"admin_superadmin"`)
- `GET /api/v1/admin/signup-requests`, `POST /api/v1/admin/signup-requests/{id|request_id}/{approve|reject|reset}`
- `GET /api/v1/admin/users`, `POST /api/v1/admin/users/{id|user_id}/{suspend|unsuspend}`
- `GET /api/v1/admin/queue`, `POST /api/v1/admin/queue/{failure_id}/{resolve|requeue}`, `POST /api/v1/admin/task-failures/{failure_id}/{resolve|requeue}`
- `GET /api/v1/admin/llm-usage`, `GET /api/v1/admin/context`, `GET /api/v1/admin/audit`, `GET /api/v1/admin/health`, `GET /api/v1/admin/system`

### 15.5 Webhook Routes (`"webhook"`)
- `POST /webhooks/slack/events`, `POST /api/v1/webhooks/slack/events` (Slack HMAC signature verification)
- `POST /webhooks/jira/{token}`, `POST /api/v1/webhooks/jira/{token}` (Jira webhook token hash verification)

---

## 16. Complete Test Suite (`backend/tests/`) Inventory & Observed Results

| Test File | Scope Covered | Latest Observed Result |
| :--- | :--- | :--- |
| `test_spec_01a_identity.py` | Multi-tenancy, org/user isolation, JWT, signup/approval, allowlist check | **15 passed** (Neon) |
| `test_spec_02_broker_and_n8n.py` | Token broker, Redis locks, template versioning (`pytest.skip` if `/n8n` unmounted) | **8 passed, 1 skipped** (in-container) |
| `test_spec_02_connections_router.py` | OAuth authorize URLs, org-scope rejection, callback state validation | **3 passed** (+ Redis-dependent test passes when Redis up) |
| `test_spec_02_dispatcher.py` | Action dispatcher contract, idempotency, classification | **5 passed** |
| `test_spec_02_ingestion.py` | Gmail poller (`GMAIL_API_BASE_URL` fixed), PDF & image attachment extraction | **3 passed** |
| `test_spec_02_resolver.py` | Connection & capability resolver | **4 passed** |
| `test_spec_02_slots.py` | Calendar slot & scheduling helpers | **5 passed** |
| `test_spec_02b_notifications.py` | Ladder engine, quiet hours, critical bypass, `/ack/{token}`, RLS (`maileo_system` grants fixed) | **9 passed** (after `009` + URL fix) |
| `test_spec_02v_verification.py` | Gap closure Parts A & C | **7 passed** |
| `test_spec_03_queue.py` | Celery queues, priorities, `sweep_stuck_work` (`STUCK_DISPATCH_MINUTES + 1` fix), visibility timeout | **16 passed** (`backend-1`) |
| `test_spec_03b_llm_reliability.py` | LLM redaction, schemas, fallback/degraded-mode rules | **11 passed** |
| `test_spec_04_context.py` | Chunking, encryption at rest, `vector(384)` retrieval, zero-leakage filters | **9 passed** |
| `test_spec_05_hardening.py` | `maileo_app` RLS isolation, `ROUTE_POLICY` completeness, deleter registry (`demo_sessions` added) | **18 passed** (Neon) |
| `test_spec_06_deployment.py` | Prod compose/Caddy/preflight validation (`pytest.skip` if `/deploy` unmounted) | **4 passed, 2 skipped** (`backend-1`) |
| `test_spec_07_executor.py` | `DirectExecutor` wave-1 golden fixtures (6 actions), idempotency, `outcome_unknown` | **13 passed** |
| **Combined Full Suite (`backend-1`)** | `docker exec -e GMAIL_API_BASE_URL= ai-email-solution-backend-1 pytest --tb=short -q` | **`131 passed, 3 skipped`** |

---

## 17. Step 4R (R1–R10) Live Queue Scenarios Summary

Executed via `scripts/run_step4r_scenarios.py` against real Linux containers (`worker`, `beat`, `backend`, `redis` AOF, `db` pgvector); complete raw output saved in [docs/verification/step4r_live_evidence_2026-12-04.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/docs/verification/step4r_live_evidence_2026-12-04.md):

1. **R1 (Priority Order):** Paused `worker-1`, enqueued 5 `pipeline` tasks + 1 `critical` task, unpaused worker → `critical` task executed first before all 5 `pipeline` tasks.
2. **R2 (Worker Kill Mid-Dispatch):** Triggered `dispatch_action` against local stub on port `8088`, executed `docker kill ai-email-solution-worker-1` mid-HTTP call → row remained `status='dispatched'`, restarted worker sent **0** duplicate calls (`1` total stub call), and `sweep_stuck_work` transitioned the row to `status='outcome_unknown'`, `error_code='OUTCOME_UNKNOWN'`.
3. **R3 (Beat Exactness & Atomic Claiming):** Seeded 3 due connections, ran 2 concurrent `tick_gmail_polls` threads → `SKIP LOCKED` ensured `Tick 1: 3`, `Tick 2: 0` (zero double-enqueue).
4. **R4 (Content-Free Payloads):** Seeded marker strings in `email_actions`; scanned 14 Redis keys and `pipeline` list → 0 content leaks (IDs only).
5. **R5 (Visibility Timeout & Countdowns):** Confirmed `visibility_timeout = 7200` and max retry countdown `<= 900s`.
6. **R6 (Restart Resilience & Redis AOF):** 4 queued tasks survived worker stop/start and Redis AOF restart, draining to `0`.
7. **R7 (End-to-End with HTTP 202):** `poll_gmail_connection` → `process_email` → `email_actions` → `POST /drafts` → `POST /execute-draft/{id}` (HTTP `202`) → `dispatch_action` (`DirectExecutor`) → `succeeded` + `draft_replies.status='Executed'`.
8. **R8 (Fairness Under Flood):** Flooded Org A with 30 `process_email` tasks; Org B's task was not starved behind Org A (`3.03s` latency).
9. **R9 (Failure Records & Superadmin View):** `deliberate_failure` recorded sanitized `task_failures` row and appeared in `GET /api/v1/admin/queue`.
10. **R10 (Redis Outage Fail-Closed):** `/health/ready` returned `503 degraded` during Redis outage and recovered to `200 ok`; locks (`BrokerBusy`), OAuth state (`RuntimeError`), queue rate budget (`(False, 60.0)`), and security rate limit (`503`) failed closed, while calendar cache failed open (`None`).

---

## 18. Notification Channels, Escalation Ladder & Compliance Controls

1. **Platform Terms & Storage Modes (STOP D, `docs/compliance/platform_terms_review.md`):**
   - **Slack:** `transient` mode — Slack message bodies are processed in-memory/ephemerally for classification/drafting and not persisted as long-term context chunks.
   - **Jira:** `stored` mode — Jira issues/comments are encrypted (`content_enc`), chunked, embedded (`vector(384)`), and access-controlled under organization RLS.
   - **Gmail:** `stored` (private) — Gmail context is encrypted and strictly scoped to the owning user (`user_id` + `organization_id`).
2. **Encryption & Content Column Audit (STOP E, `docs/security/content_columns.md`):**
   - Marker sweep verified **0 plaintext leaks** across **153 columns** in **35 tables**.
   - OAuth tokens and sensitive contact values use Fernet encryption (`TOKEN_ENCRYPTION_KEYS`) via `app/broker/encryption.py`; contact uniqueness checks use keyed HMAC-SHA256 (`value_hash`).
3. **Notification Ladder & Provider State (`backend/app/notifications/`, `009_notification_channels.sql`):**
   - **Quiet Hours & Critical Bypass:** Ordinary alerts during a user's quiet-hours window are suppressed; `critical` alerts with `critical_bypasses_quiet=true` bypass quiet hours.
   - **Deduplication & Storm Control:** 30-minute deduplication bucket (`dedupe_key`) and digest threshold (`>= 10` alerts/hour).
   - **Default Alerts:** Minimal text only — email subjects and bodies are never leaked into push/SMS/Telegram notifications.
   - **Provider State (`channel_provider_state`):** `telegram` (`enabled=true`), `webpush` (`enabled=true`), `twilio_sms` (`enabled=false`), `twilio_voice` (`enabled=false`), `android_gateway` (`enabled=false`, verified in Phase G E3).

---

## 19. Exact First Prompt for the New Chat

Paste this prompt to start the new session cleanly:

```text
Read handoff.md, docs/AGENT_RULES.md, docs/verification/STATUS.md, and new_plan/maileo_spec_phase_g_live_integration_testing.md.

Let's continue Phase G from handoff.md:
1. Check which .env credentials are now SET (without printing secrets), especially GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET.
2. Rebuild the backend Docker image (docker compose build backend) so all handoff.md fixes are baked in.
3. Run all newly unblocked Phase G live tests (Google OAuth/Calendar, Slack, Jira, Telegram/WebPush/Twilio) and update docs/verification/STATUS.md with raw evidence.
4. Let me know if any credentials or inputs are still missing. /ponytail
```

---

## 20. Operational Runbooks, CLI Commands & Verified Gotchas

### 20.1 Production Compose (`deploy/docker-compose.prod.yml`)
1. **Starting the Production Stack Locally (Windows PowerShell):**
   ```powershell
   $env:DOMAIN = 'localhost'
   $env:BACKEND_IMAGE = 'ai-email-solution-backend:latest'
   docker compose -f deploy/docker-compose.prod.yml up -d
   docker ps --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}"
   ```
   - **Gotcha 1 (`DOMAIN`):** `docker compose` interpolates `${DOMAIN}` from the shell environment or root `.env`, **not** from `deploy/.env.prod`. If `DOMAIN` is unset, `maileo_caddy` enters a `Restarting (1)` loop.
   - **Gotcha 2 (`deploy/.env.prod`):** Ensure `DATABASE_URL`, `SYSTEM_DATABASE_URL`, and `MIGRATION_DATABASE_URL` point to Neon (`NEON_DATABASE_URL`) and `REDIS_URL=redis://redis:6379/0` (never `localhost:6379`).
   - **Gotcha 3 (`GMAIL_API_BASE_URL`):** Leave `GMAIL_API_BASE_URL=` empty for real Gmail API calls, or set `GMAIL_API_BASE_URL=http://host.docker.internal:8088` when running stub-backed walkthroughs.

### 20.2 Dev Compose (`docker-compose.yml`) & Image Builds
1. **Rebuilding Slim Backend & Worker (with Baked Embedder):**
   ```powershell
   docker compose build backend worker
   ```
   - `backend` builds with `ARG BAKE_EMBEDDER=false` (`893 MB`).
   - `worker` builds with `ARG BAKE_EMBEDDER=true` (`1.02 GB`, `BAAI/bge-small-en-v1.5` cached in `/app/.fastembed_cache`).
   - `backend/.dockerignore` excludes `.fastembed_cache`, `__pycache__`, and `.pytest_cache` from the build context.
2. **Offline Verification of Baked Embedder:**
   ```powershell
   docker run --rm --network none ai-email-solution-worker python -c "from fastembed import TextEmbedding; list(TextEmbedding('BAAI/bge-small-en-v1.5').embed(['offline test'])); print('OFFLINE_OK')"
   ```

### 20.3 Maileo CLI (`python -m app.cli`)
1. **Context Retrieval Evaluation (Quality Gate C6):**
   ```powershell
   docker exec ai-email-solution-backend-1 python -m app.cli context eval
   ```
   - Verified baseline: `Recall@5: 93.3% (14/15)`, `Privacy Leakage Violations: 0`, `Latency p50: 29.8ms`, `p95: 36.3ms`.
2. **Re-embed All Chunks (Must Run on `worker`):**
   ```powershell
   docker exec ai-email-solution-worker-1 python -m app.cli context reembed
   ```
   - Verified output: `Active Embedder: BAAI/bge-small-en-v1.5 (dim=384)`, `49/49 chunks updated`.
3. **n8n Cleanup CLI (Retained Fallback Management):**
   ```powershell
   docker exec ai-email-solution-backend-1 python -m app.cli n8n cleanup-all --dry-run
   docker exec ai-email-solution-backend-1 python -m app.cli n8n cleanup-all
   ```
   - Sets `provisioned_workflows.status = 'retired'` (matching `provisioned_workflows_status_check`).

### 20.4 Backup & Restore Drill (Verified on Postgres)
```powershell
@'
set -e
psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "CREATE TABLE IF NOT EXISTS _backup_drill (id INT PRIMARY KEY, val TEXT); INSERT INTO _backup_drill VALUES (1, 'maileo-drill-ok') ON CONFLICT (id) DO UPDATE SET val = EXCLUDED.val;"
pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -t _backup_drill > /tmp/drill.sql
psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "DROP TABLE _backup_drill;"
psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" < /tmp/drill.sql
psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT * FROM _backup_drill; DROP TABLE _backup_drill;"
'@ | docker exec -i ai-email-solution-db-1 sh
```

### 20.5 Testing & Frontend Build Commands
1. **Full Pytest Suite in Container:**
   ```powershell
   docker exec -e GMAIL_API_BASE_URL= ai-email-solution-backend-1 pytest --tb=short -q
   ```
   - Verified result: `131 passed, 3 skipped` (3 skips are `/n8n` and `/deploy` host-only artifacts not mounted in `/app`).
2. **Spec 05 Hardening & RLS Against Neon:**
   ```powershell
   python -c "import os; from dotenv import load_dotenv; load_dotenv('.env'); os.environ['DATABASE_URL'] = os.environ['NEON_DATABASE_URL']; import pytest, sys; sys.exit(pytest.main(['backend/tests/test_spec_05_hardening.py', '--tb=short', '-q']))"
   ```
   - Verified result: `18 passed`.
3. **Frontend Production Build:**
   ```powershell
   cd frontend; npm run build
   ```
   - Verified result: `✓ built in 2.33s` (`dist/assets/index-CkjpYfdB.js`).

### 20.6 Windows PowerShell 5.1 Shell Rules
- Do **not** use `&&` or `||` in `run_command` (use `;` and check `$LASTEXITCODE` or `$?`).
- Do **not** assume `rg`, `grep`, `head`, or `tail` exist — use `Select-String`, `Get-ChildItem`, `Get-Content` instead.
- For multi-line Python or SQL passed via stdin to `docker exec -i` or `python -`, use PowerShell single-quoted here-strings `@' ... '@` to prevent variable expansion or quote mangling.

---

## 21. Spec-by-Spec Deep Status Ledger (`01`–`07` & `Demo`)

| Spec | Title | Current Status | Concrete Verification & Open Gates |
| :--- | :--- | :--- | :--- |
| **Spec 01** | Foundation Architecture | Implemented but unverified | Migrations `001`–`012` applied on Neon (`PostgreSQL 18.7`, `pgvector 0.8.7`). Multi-tenant RLS verified via `test_spec_05_hardening.py` (`18/18`). |
| **Spec 01a** | Identity Amendments | **Verified** (unit/DB) | `test_spec_01a_identity.py`: `15 passed` against Neon (`organizations`, `users`, JWT, signup approval, allowlist). |
| **Spec 02** | Connections, Broker & Executors | Implemented but unverified | Unit/DB tests pass (`dispatcher` 5, `ingestion` 3, `resolver` 4, `slots` 5, `broker` 8/9 + 1 skip); live Google/Slack/Jira OAuth **Blocked on operator** (`GOOGLE_CLIENT_*`, `SLACK_CLIENT_*`, `JIRA_CLIENT_*`). |
| **Spec 02b** | Notification Channels | Implemented but unverified | `test_spec_02b_notifications.py`: `9 passed` (`maileo_system` grants fixed in `009`); `android_gateway` confirmed disabled; live Telegram/WebPush/Twilio **Blocked on operator** (missing `.env` creds). |
| **Spec 02V** | Verification & Gap Closure | Implemented but unverified | `test_spec_02v_verification.py`: `7 passed`; Part D **Blocked on operator** (external OAuth credentials). |
| **Spec 03** | Async Queue, Fairness & Dead Letters | **Verified** | Step 4R R1–R10 passed in [step4r_live_evidence_2026-12-04.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/docs/verification/step4r_live_evidence_2026-12-04.md); `test_spec_03_queue.py`: `16/16` (`test_14` fixed for `STUCK_DISPATCH_MINUTES=10`). |
| **Spec 03b** | LLM Reliability & Fallbacks | **Verified** (live Groq baseline) | `test_spec_03b_llm_reliability.py`: `11 passed`; live Groq `qwen/qwen3.8-27b` (`200`, `1610 ms`) + `LLMGateway` failover (`groq` → `gemini` 8.0s → `openrouter/free`) verified. |
| **Spec 04** | Context Store & Retrieval | **Verified** (Step 5) | `BAAI/bge-small-en-v1.5` (`384`-dim) baked into `worker` (`OFFLINE_OK`), `49/49` chunks re-embedded, `context eval` `Recall@5: 93.3%`, 20k-chunk RLS query `22.962 ms`. |
| **Spec 05** | Hardening, Security & RLS | **Verified** | `test_spec_05_hardening.py`: `18 passed` on Neon (`demo_sessions` RLS + `REGISTERED_TENANT_DELETERS`, `ROUTE_POLICY` completeness). |
| **Spec 06** | Deployment & Operations | **Verified** (local prod stack) | `deploy/docker-compose.prod.yml` updated (Neon, no `postgres:`), `maileo_backend` `/health/ready` `200 ok`, 5-stage stub walkthrough (`poll -> classify -> draft -> approve -> dispatch` = `succeeded`), `pg_dump` restore & rollback drills passed, `e2-micro` finalized in `sizing_decision.md`. |
| **Spec 07** | Executor Decision & n8n Final State | **Verified** | `EXECUTOR_BACKEND=direct`, `Drafts.jsx` webhook replaced, `n8n cleanup-all` retired `provisioned_workflows`, `131 passed, 3 skipped` in `backend-1`; `N8nExecutor` retained for 1 release per E3. |
| **Demo & Gateway** | Demo-Mode, Neon & Multi-Provider LLM Gateway | **Verified** | Canonical `/demo/*`, `DirectExecutor` allowlist guard (60s Redis cache, `platform_headers`/`platform_body`), real Gmail SMTP (`250 2.0.0 OK`), live Slack `chat.postMessage` (`200`), live Jira `create_issue` + `add_comment` (`201`), `LLMGateway` T6 failover (`'ok'` logged in `llm_usage`). |

---

## 22. Phase G Live Integration Execution Plan (Detailed Checklist for Next Session)

Reference spec: [new_plan/maileo_spec_phase_g_live_integration_testing.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/new_plan/maileo_spec_phase_g_live_integration_testing.md).

### 22.1 Pre-Flight Verification
1. **Check `.env` Credential Readiness (Never Echo Values):**
   - Verify `SET` vs `MISSING/PLACEHOLDER` for:
     - `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`
     - `SLACK_CLIENT_ID`, `SLACK_CLIENT_SECRET`, `SLACK_SIGNING_SECRET`
     - `JIRA_CLIENT_ID`, `JIRA_CLIENT_SECRET`
     - `TELEGRAM_BOT_TOKEN`, `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`
     - `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`
2. **Rebuild Backend Docker Image:**
   - Run `docker compose build backend` so all edits applied via `docker cp` (`demo_routes.py`, `executor.py`, `main.py`, `routes_policy.py`, `gateway.py`) are baked into `ai-email-solution-backend:latest`.
   - Start stack (`docker compose up -d` or `deploy/docker-compose.prod.yml` with `$env:DOMAIN='localhost'`).

### 22.2 Part B — Google OAuth, Gmail & Google Calendar (Once `GOOGLE_CLIENT_*` Are Set)
1. **B1 (Live OAuth & Token Refresh):**
   - Trigger `POST /api/v1/connections/google/authorize` → complete OAuth consent in browser → callback stores encrypted tokens (`Fernet`) in `platform_connections` and consent record in `google_consent_ledger`.
   - Trigger token refresh via `token_broker` / `get_valid_access_token` and confirm refreshed token persists without logging plaintext tokens.
2. **B2 (Live Google Calendar API):**
   - Execute `freebusy_query` and `create_event` via `DirectExecutor` against the real Google Calendar API (`https://www.googleapis.com/calendar/v3/...`) and paste the sanitized event ID / response.
3. **B3 (Real Gmail Attachment Extraction):**
   - Send a real email with a PDF and image attachment to the connected Gmail account, run `poll_gmail_connection` + `process_email`, and confirm `_extract_attachment_summaries` extracts text/metadata.
4. **B4 (Groq Privacy-Page Check):**
   - Re-verify Groq's data retention / training controls documentation matches `docs/compliance/platform_terms_review.md`.

### 22.3 Part C — Multi-Tenant Slack (Once `SLACK_CLIENT_*` & `SLACK_SIGNING_SECRET` Are Set)
1. **C1 (Slack OAuth):** Connect a workspace via `/api/v1/connections/slack/authorize` and verify `platform_connections` row scoped to `organization_id`.
2. **C2 (Inbound Slack Ingestion):** Post a real message in the connected workspace → verify `/webhooks/slack/events` ingests, classifies, and generates a draft.
3. **C3 (`post_message`):** *(Already verified live with `DEMO_SLACK_BOT_TOKEN`: `200 True`, `ts: 1796736243.479339`.)* Re-verify with multi-tenant OAuth token once connected.
4. **C4 (Webhook Signature Verification):** Send 1 request with valid `X-Slack-Signature` (accepted `200`) and 1 with invalid signature (rejected `401`/`403`).
5. **C5 (`transient` Storage Mode):** Confirm Slack message content is not persisted into `context_chunks` (`source_type='slack'`).
6. **C6 (Slack Escalation):** Test approval/escalation alert delivery and quiet-hours behavior.

### 22.4 Part D — Multi-Tenant Jira (Once `JIRA_CLIENT_*` Are Set)
1. **D1 (Jira OAuth):** Connect an Atlassian site via `/api/v1/connections/jira/authorize` and verify `platform_connections` row scoped to `organization_id`.
2. **D2 (Jira Inbound Webhooks):** Trigger a real issue/comment event → verify `/webhooks/jira/{token}` triggers classification and draft generation.
3. **D3–D4 (`create_issue` & `add_comment`):** *(Already verified live with `DEMO_JIRA_*`: `SCRUM-3`, `MAIL-1`, `201`.)* Re-verify with multi-tenant OAuth token once connected.
4. **D5 (Jira Webhook Token Verification):** Test valid vs invalid `{token}` on `/webhooks/jira/{token}`.
5. **D6 (`stored` Context Mode & RLS):** Confirm Jira context is encrypted (`content_enc`), embedded (`vector(384)`), and isolated across organizations under `maileo_app` RLS.

### 22.5 Part E — Telegram & Web Push (Once `TELEGRAM_BOT_TOKEN` & `VAPID_*` Are Set)
1. **E1 (Telegram):** Connect a real Telegram chat, send a test notification, confirm delivery.
2. **E2 (Web Push):** Register a real browser push subscription and deliver an actual Web Push notification.
3. **E3 (Android Gateway):** *(Already verified disabled: `('android_gateway', False, 'normal')`.)*
4. **E4 (Quiet Hours & Critical Bypass):** Trigger an ordinary alert during quiet hours (suppressed) and a `critical` alert during the same window (bypasses quiet hours and delivers).

### 22.6 Part F — Twilio (Only After Operator Twilio Console Check & `TWILIO_*` Set)
1. **F1:** Confirm operator Twilio console check is complete.
2. **F2:** Test phone number verification (`contact_methods` `value_enc` + `value_hash`).
3. **F3:** Test SMS/Voice escalation delivery for a critical alert and paste the Twilio SID/status (never logging phone numbers).

### 22.7 Part G — Final Cross-Cutting Verification & `STATUS.md`
1. **G1 (Cross-Tenant Isolation with Real Data):** With Gmail, Slack, and Jira connected for Tenant A, verify Tenant B (`maileo_app`) cannot read any of Tenant A's rows.
2. **G2 (Full Suite With Live Env):** Re-run `pytest` inside rebuilt `ai-email-solution-backend-1` and paste full output.
3. **G3 (Groq Baseline):** *(Already verified live: `qwen/qwen3.8-27b`, `200`, `1610 ms` — later updated to `openai/gpt-oss-120b` on 2026-12-15; see Section 23.)*
4. **G4 (`STATUS.md`):** Update [docs/verification/STATUS.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/docs/verification/STATUS.md) with pasted raw evidence for every newly verified spec.

---

## 23. Full-Audit, Functional Fixes & Remediation Closeout (2026-12-09 to 2026-12-21)

### 23.1 Settled Operator Decisions (Superseding Prior Holds)
- **CI-8 / `N8nExecutor` Deletion (Closed 2026-12-16):** Operator explicitly approved removing all 4 cleanup classes (`"I approve all 4 classes to be removed from the project, also go ahead and finish pahse 19 as well please."`). `backend/app/n8n/`, `N8nExecutor`, `N8nClient`, `ensure_n8n_credential_synced`, `cmd_n8n_*`, `backend/app/dispatcher.py`, and `backend/app/credential_broker.py` are completely removed (`0` grep hits across `backend/app/`). `DirectExecutor` (`EXECUTOR_BACKEND=direct`) is the sole executor.
- **STOP G / Gemini Paid-Terms Gate (Closed 2026-12-21):** Operator decided to leave Gemini on its free-tier/unconfirmed status permanently (`GEMINI_PAID_TERMS_CONFIRMED` stays unset/false).
- **ISS-005 / Old Groq Key (Mitigated 2026-12-21):** Operator rotated `GROQ_API_KEY`. Direct call with old key (`last4=yQf5` from `b77df04f3bf3`) returned `401 invalid_api_key`. Key string remains in 3 historical commits (`0bc659c3bbc2`, `222f3f26d939`, `b77df04f3bf3`) on `audit/full-2026-12-09`, `main`, and `remotes/origin/main`; git-history scrub is optional and operator-gated.

### 23.2 Audit Reports & Evidence Artifacts (`docs/verification/full_audit_2026-12-09/`)
- `phase_00.md`–`phase_19.md`, `PROGRESS.md`, `issues_register.md`, `fix_register.md`, `cleanup_inventory.md`, `external_objects_ledger.md`
- `FINAL_REPORT.md` (19-phase audit closeout)
- `EVIDENCE_AND_CLARIFICATION_RESPONSE.md` (verbatim raw evidence dump for Phases 0–17 & Sections B–H)
- `REMEDIATION_AND_CLOSEOUT_REPORT.md` (Parts A–F remediation pass; pre-remediation Neon `pg_dump` saved at `C:\Users\123ta\maileo_backups\neon_pre_remediation_2026-12-21.sql`, `975,588` bytes)
- `DOCKER_REVERIFY_AND_CLOSEOUT_REPORT.md` (Scratch PG18 Pass 1 & Pass 2, container re-tests, `pip freeze`, `A6` static analysis baseline)
- `FINAL_BUGFIXES_AND_AUDIT_CLOSEOUT_REPORT.md` (full 80-file `mypy` sweep, `react-router-dom@7.18.8` upgrade, verbatim `STATUS.md`)
- Interview study pack generated in `INTERVIEW_PREP/` (`00`–`14`, `MAILEO_MASTER_INTERVIEW_GUIDE.md`, `Maileo_Complete_Interview_Mastery_Pack.pdf`).

### 23.3 Functional & UI Fixes Completed
1. **Dev Auto-Login & Retention:** Added `POST /auth/dev-session` in `backend/app/auth_routes.py` (strictly gated to `APP_ENV=development` and `AUTO_LOGIN_DEMO_USER=true`, registered as `"public"` in `routes_policy.py`), enabled `VITE_DEV_AUTO_LOGIN=true` in `frontend/src/contexts/AuthContext.jsx` + `frontend/.env`, extended important-email retention to 90 days (30 days regular) in `backend/app/retention/service.py`, and raised `GET /process-email` `LIMIT` to `100` in `main.py`.
2. **LLM Classification & Redaction Pipeline:**
   - Switched `GROQ_MODEL` in `backend/.env` and `backend/app/ai/client.py` from `llama-3.3-70b-versatile` (which returned `404 model_not_found`) to `openai/gpt-oss-120b`.
   - Fixed `GroqProvider.complete_json` to ensure `"json"` appears in `messages` when `response_format={"type": "json_object"}` is used (fixing `400`).
   - Fixed `RE_ORIGINAL_MSG` in `backend/app/ai/redaction.py` so `From: ... Subject: ...` headers at index `0` no longer wipe the email body to `""`.
   - Updated `classify_v1.md` and `RuleBasedProvider` to prevent promotional/marketing fake-urgency emails from hitting `Urgent_Fire` while catching real release blockers (`BLOCKER`, `CI gate`, `hotfix`, `escalation`).
3. **Draft Creation, Vision Parsing & Slack Test Alert:**
   - Fixed `POST /drafts` in `main.py` (`HTTPException(500)` + fallback draft content) and added `promoteToDraft` + direct `Draft` button on email cards in `frontend/src/components/IntelligenceFeed.jsx` (plus `formatEmailText` HTML stripping).
   - Extended `_extract_attachment_summaries` in `gmail_poller.py` (`text/plain`, `text/csv`, `application/json`) and `parse_vision_analysis` in `vision_parser.py` (`[PDF:]`, `[Image:]`, `[Attachment:]` parsing); cleaned up `VisionArchive_Enhanced.jsx` with click-to-inspect modal.
   - Fixed Slack **Test Alert** (`ConnectionsPage.jsx` + `POST /api/v1/connections/{id}/test` calling `slack.com/api/chat.postMessage`).

### 23.4 Migrations, Security Hardening & Static Analysis Fixes
- **Migrations `002`, `013`, `014`, `015`:**
  - `backend/app/init_db.py` (`ISS-003`): creates `knowledge_base` before `001`.
  - `backend/migrations/002_provisioned_workflows.sql` (`ISS-004`): guarded dead `action_type` and `platform` indexes (verified outcome (a) unused). Scratch PG18 Pass 1 (`15/15 OK`) & Pass 2 (`15/15 OK`).
  - `013_cleanup_unused_demo_tables.sql`: dropped `demo_items` & `llm_call_log` on Neon (`37` tables) & `db-1`.
  - `014_demo_rls_and_grants.sql`: added RLS/grants on `demo_sessions` & `demo_outbound_allowlist` (`ISS-015`) and dropped `audit_log` org FK (`ISS-019`) on Neon & `db-1`; local `maileo_app` RLS matrix passed (`SELECT=0 | UPDATE=0 | DELETE=0 | INSERT_WRONG_ORG_DENIED=True`).
  - `015_schema_migrations.sql`: created & seeded `schema_migrations` (`16` SQL files) on both Neon & `db-1`.
- **Security & Error-Handling Fixes (`main.py`, `auth.py`, `notifications.py`, `context/routes.py`, `demo_routes.py`, `token_broker.py`):**
  - `ISS-011` (`context/routes.py`): Slack webhook fails closed (`503`) if `SLACK_SIGNING_SECRET` is unset in `production`.
  - `notifications.py`: `code_preview` restricted to non-production; Telegram webhook uses `hmac.compare_digest` + `503` in prod + `TELEGRAM_WEBHOOK_SECRET_TOKEN` check; `alert_id: UUID` (`ISS-016` -> `422`); added missing `json`/`uuid` imports.
  - `auth.py`: fails closed at import in `production` if `JWT_SECRET_KEY` is missing/default/`<32` chars; deleted duplicate `get_db_connection()` that shadowed `app.database.get_db_connection`.
  - `main.py`: deleted blocking `requests.log` middleware; `CORSMiddleware` reads `FRONTEND_URL`; replaced 13 raw `psycopg2.connect` calls with `get_db_connection(org_id=...)`; added `Depends(get_organization_id)` + RLS + `404`/`500` on `PATCH /email-actions/{id}/set-time` and `/confirm` (both verified `401` unauthenticated); `DELETE /drafts/{id}` returns `404` when `rowcount == 0` (`ISS-018`).
  - `demo_routes.py` & `ratelimit.py`: `POST /demo/session` IP rate limit `10/60s` (`ISS-020` -> `429`), `simulate-inbound` `50k` char cap (`ISS-025` -> `413`), restored `_allowlist_for`.
  - `token_broker.py`, `dispatch/dispatcher.py`, `context_tasks.py`, `slots.py`, `signals.py`, `chunking.py`: added `if not conn:` + `_require_token` guards, removed dead `ensure_n8n_credential_synced` call, added `import uuid` and `None`/type guards.
- **Dependencies & Frontend:** `backend/requirements.txt` pinned (`22/22`, `pip-audit`: `0` vulns); `axios@1.22.0`, `react-router-dom@7.18.8`, `npm audit --omit=dev` -> **`found 0 vulnerabilities`**; `frontend/eslint.config.js` (`0 errors, 50 warnings`); `frontend/vite.config.js` (`host: '127.0.0.1'`); `.env.example` expanded (`ISS-027`); `deploy/docker-compose.prod.yml` `version` removed.

### 23.5 Latest Verified State & Remaining Open Items
- **Verified checks (2026-12-21):**
  - `pytest --tb=short -q` (in `ai-email-solution-backend-1`): **`131 passed, 2 skipped, 3 warnings in 46.64s`**
  - `/health/ready`: **`200`**; unauthenticated `PATCH /email-actions/1/set-time` & `/confirm`: **`401`**, **`401`**
  - `cd frontend; npm run build`: **`✓ built in 1.15s`**; `npm run lint`: **`0 errors, 50 warnings`**; `npm audit --omit=dev`: **`found 0 vulnerabilities`**
- **Open / Next Actions:**
  1. **Uncommitted changes on `audit/full-2026-12-09`:** Review `git status` and commit cleanly when ready.
  2. **Google OAuth reconnect + 2 Gmail test messages (`1a25b0e475dc0a43`, `1a25b0f5ba0f250c`):** Both `tcjexample@gmail.com` connections in `db-1` are `needs_reconnect` (7-day Testing-mode expiry); reconnect Google OAuth in UI, then trash those 2 messages (or leave as-is) and update `external_objects_ledger.md`.
  3. **Optional Operator Decisions:** Git-history scrub for old Groq key (commits `0bc659c3bbc2`, `222f3f26d939`, `b77df04f3bf3`) and local `db-1` PG 15.4 → PG 18 volume migration (`pg_dump`/`pg_restore`).
  4. **Deferred (Out of Audit Scope):** Telegram/Twilio live tests (missing `.env` credentials), 30-minute Celery soak test, and `tc`/disk-pressure fault injection.

---

## 24. Multi-Agent Extension (Phases 1–6) & Fresh-Machine Recovery Guide

### 24.1 Multi-Agent Architecture Summary (Implemented 2026-12-21, `154 passed, 2 skipped`)
1. **Phase 1 — Data Model & Scaffold (`016_projects_tasks_and_agent_scaffold.sql`):**
   - Added tenant-scoped, RLS-enforced tables `projects`, `tasks`, `schedule_items`, and `project_source_links` (dropped empty legacy `tasks` table and removed it from `backend/app/init_db.py`; registered all 4 tables in `REGISTERED_TENANT_DELETERS` in `backend/app/retention/service.py`).
   - Wired LangGraph `1.2.25` compiled subgraphs-as-nodes into `backend/app/graph.py` (`graph_app`) and `backend/app/agent_state.py`.
2. **Phase 2 — Context / Project-Mapping Agent (`backend/app/agents/context_agent/`):**
   - `classifier.py`: Deterministic 3-way classifier (`legitimate_actionable`, `fyi_informational`, `spam_noise`), verified `66/66 (1.0000)` via `backend/scripts_phase2_eval.py`.
   - `project_mapper.py`: Auto-creates `projects` (`creation_source='auto'`) or matches existing active projects via explicit thread/Jira key, normalized name match, or semantic similarity (`SEMANTIC_MATCH_THRESHOLD=0.75`), recording `project_source_links`.
   - `task_extractor.py`: Extracts `tasks`, disambiguates status updates (`done`, `blocked`, `in_progress`) on replies, and derives `schedule_items` for concrete dates/times (including natural-language month-day and timezone offsets).
3. **Phase 3 — Platform / Integration Agent (`backend/app/agents/platform_agent/`):**
   - `base.py` (`PlatformConnector`), `slack.py` (`SlackConnector`, preserving `ISS-011` fail-closed signature check), `jira.py` (`JiraConnector`, `cloud_id` resolution + Atlassian token refresh), `memory.py` (Redis `platform:facts:*` raw metadata only, no message bodies or project judgments), `guardrails.py` (`<<<UNTRUSTED_CONTENT>>>` + control-spoof redaction + `enqueue_prepared_action_for_approval`).
   - Removed old direct Slack/Jira builders/classifiers from `backend/app/dispatch/builders.py` and `classifiers.py` (`0` stale grep hits).
4. **Phase 4 — Main Agent Supervisor Refactor (`backend/app/graph.py`):**
   - `route_supervisor`, `route_after_platform`, `route_after_context` preserve backward-compatible 4-node default intake while routing `platform_event` / `full_pipeline` through Platform Agent → Context Agent → Main Agent → human approval gate (`action_requests` / `DirectExecutor`).
   - Added 16 multi-agent handoff adversarial tests (`test_phase4_supervisor_and_handoffs.py`) and re-verified Demo-mode allowlist interception.
5. **Phase 5 — Task/Schedule Feature & UI (`backend/app/routers/projects.py`, `frontend/src/components/Projects.jsx`):**
   - Added `GET/POST /api/v1/projects`, `GET /api/v1/projects/{id}`, `GET /api/v1/tasks`, `PATCH /api/v1/tasks/{id}`, `GET /api/v1/schedule-items` (registered in `routes_policy.py` as `"org_scoped"`).
   - Built `Projects.jsx`, wired into `Sidebar.jsx` (`Projects & Tasks`) and `App.jsx` (`/projects`), verified via `npm run build` (`✓ built in 1.17s`) and live browser QA (`0` console errors).
6. **Phase 6 — Integration Audit (`backend/tests/test_phase6_integration_audit.py`):**
   - Added graceful degradation (`status="degraded_manual_review"`) on sub-agent failures/timeouts.
   - Verified 5 E2E scenarios, performance sanity (`single_mean_ms=36.57`, `multi_mean_ms=62.52`), live Slack (`200`) & Jira (`201 MAIL-4`, comment `10035`), updated `docs/ops/architecture_overview.md` and `docs/verification/STATUS.md`.

### 24.2 Fresh Windows Re-Install Recovery Steps
1. **Before wiping Windows (manual backup):** Copy your `.env`, `backend/.env`, `frontend/.env`, and `deploy/.env.prod` (which are gitignored and **never** pushed to GitHub) to a secure password manager or USB drive.
2. **After reinstalling Windows:**
   - Install **Git**, **Docker Desktop**, **Node.js (LTS)**, and **Python 3.11**.
   - Clone `https://github.com/Tanishq-j/AI-email.git` and checkout `audit/full-2026-12-09` (or `main` if merged).
   - Restore `.env`, `backend/.env`, `frontend/.env`, `deploy/.env.prod` (or recreate from `.env.example` / `frontend/.env.example` / `deploy/.env.prod.example`).
   - Run `docker compose up -d --build` to start `db`, `redis`, `backend`, `worker`, `beat`.
   - Apply migrations `001`–`016` to fresh local `db-1` (and apply `016_projects_tasks_and_agent_scaffold.sql` to remote Neon once ready).
   - Run `docker exec -e GMAIL_API_BASE_URL= ai-email-solution-backend-1 pytest --tb=short -q` (expected: `154 passed, 2 skipped`) and `cd frontend; npm install; npm run build`.
