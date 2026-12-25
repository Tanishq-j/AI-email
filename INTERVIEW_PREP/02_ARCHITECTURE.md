# 02 — System Architecture

> **30-Second Summary:** Maileo separates a stateless FastAPI API (`backend`) from a 5-queue Celery worker (`worker`) and Beat scheduler (`beat`) over Redis 7, backed by external Neon PostgreSQL 18.7 (`pgvector`). Every diagram below matches the actual code in `backend/app/`.

---

## 1. System Context Diagram

```mermaid
flowchart LR
    User["Authenticated User / Admin (Browser)"] -->|"HTTPS / JWT"| FE["React SPA (Vite / Cloudflare Pages)"]
    Visitor["Public Demo Visitor"] -->|"Demo Session Token"| FE
    FE -->|"REST API"| API["FastAPI Backend (:8000)"]
    API <-->|"OAuth 2.0 / REST"| Google["Google (Gmail & Calendar APIs)"]
    API <-->|"OAuth 2.0 / Events Webhook"| Slack["Slack API"]
    API <-->|"OAuth 2.0 (3LO) / REST / Webhook"| Jira["Atlassian Jira Cloud"]
    API -->|"LLMGateway (HTTPS)"| LLM["Groq -> Gemini -> OpenRouter"]
    API -->|"Alerts"| Notif["Telegram / Web Push / Twilio"]
```

**Walkthrough:** Users interact through the React SPA, which calls the FastAPI backend. Public visitors use `/demo` without Google login. The backend orchestrates OAuth, webhooks, LLM calls (Groq primary, Gemini/OpenRouter failover), and external actions across Google, Slack, Jira, and notification channels.

**Say it in 60 seconds:** *"Maileo sits between a user's inbox/collaboration tools and a React dashboard. FastAPI handles auth, webhooks, and API requests, while Celery workers asynchronously ingest emails, run our LangGraph AI pipeline, embed context into pgvector, and execute user-approved actions against Gmail, Calendar, Slack, and Jira."*

---

## 2. Container / Component Diagram

```mermaid
flowchart TB
    subgraph VM["Single VM / Docker Compose Stack (~524 MiB idle)"]
        Caddy["Caddy 2.8 Reverse Proxy (80/443)"] --> Backend["FastAPI Backend (backend-1, 143 MiB)"]
        Backend -->|"IDs only"| Redis["Redis 7 AOF (12 MiB, 150MB max)"]
        Beat["Celery Beat (beat-1, 145 MiB)"] -->|"tick_gmail_polls / sweep"| Redis
        Redis -->|"critical > actions > pipeline > ingest > maintenance"| Worker["Celery Worker (worker-1, 223-294 MiB, FastEmbed ONNX)"]
    end
    Backend -->|"maileo_app (RLS) / maileo_system"| Neon["Neon Serverless Postgres 18.7 + pgvector 0.8.7"]
    Worker -->|"maileo_system + DirectExecutor"| Neon
    Worker -->|"Direct HTTP (httpx)"| Providers["Gmail / Calendar / Slack / Jira / LLMs"]
```

**Walkthrough:** Caddy terminates TLS and proxies to FastAPI. Redis holds only task IDs, distributed locks, rate limits, and LLM cooldowns (`150 MB`, `noeviction`, AOF). Only the Celery `worker` image bakes the FastEmbed ONNX model (`BAAI/bge-small-en-v1.5`), keeping `backend` slim (`893 MB` image). All persistent data lives in external Neon Postgres.

**Say it in 60 seconds:** *"We run 4 lightweight containers locally — Caddy, FastAPI, Celery Worker, Celery Beat, and Redis — while offloading Postgres to Neon Serverless. By stripping n8n out in favor of DirectExecutor and baking FastEmbed only into the worker image, the entire stack runs in ~542 MiB RSS on a 1 GB GCP e2-micro VM."*

---

## 3. Sequence Diagrams (Happy Path & Failure Path)

### 3A. Happy Path: Email Arrives → Classify → RAG → Draft → User Approves → Dispatch

```mermaid
sequenceDiagram
    participant Beat as Celery Beat
    participant Poller as Gmail Poller (ingest)
    participant Worker as Pipeline Worker
    participant LG as LangGraph + LLMGateway
    participant DB as Postgres + pgvector
    participant User as User (UI)
    participant Exec as DirectExecutor (actions)

    Beat->>Poller: tick_gmail_polls (SKIP LOCKED)
    Poller->>DB: INSERT ingested_messages ON CONFLICT DO NOTHING
    Poller->>Worker: process_email.delay(conn_id, msg_id)
    Worker->>LG: identity -> classification -> researcher (if urgent/action/sched)
    LG->>DB: pgvector similarity query (RLS app.current_org_id)
    LG->>Worker: planner_node -> command_package + draft
    Worker->>DB: INSERT email_actions + draft_replies (Pending)
    User->>Exec: POST /execute-draft/{id} -> HTTP 202 (action_requests pending)
    Exec->>DB: UPDATE status = 'dispatched' (before HTTP!)
    Exec->>Providers: httpx POST Gmail messages/send
    Exec->>DB: UPDATE status = 'succeeded', draft = 'Executed'
```

### 3B. Failure Path: Worker Crash Mid-Dispatch (At-Most-Once Safety)

```mermaid
sequenceDiagram
    participant Exec as DirectExecutor (actions)
    participant DB as Postgres
    participant Gmail as Gmail API
    participant Sweeper as sweep_stuck_work

    Exec->>DB: UPDATE action_requests SET status='dispatched', dispatched_at=now()
    Exec->>Gmail: POST /gmail/v1/users/me/messages/send
    Note over Exec: Worker killed mid-HTTP call (OOM / SIGKILL)
    Note over Exec: Restarted worker sees status='dispatched' -> NO-OP (never auto-retries)
    Sweeper->>DB: Find status='dispatched' older than STUCK_DISPATCH_MINUTES (10m)
    Sweeper->>DB: UPDATE status='outcome_unknown', draft='send_unknown'
```

**Say it in 60 seconds:** *"For outbound actions, we guarantee at-most-once execution. Before making any HTTP call, the worker flips `action_requests.status` from `pending` to `dispatched` in Postgres. If the worker crashes mid-request, Celery never auto-retries it. Instead, a periodic sweeper marks rows stuck in `dispatched` over 10 minutes as `outcome_unknown` so the user can verify before retrying."*

---

## 4. LangGraph Agent State & Data Model

```mermaid
flowchart LR
    START((START)) --> ID["identity_node (pure Python)"]
    ID --> CLF["classification_node (LLM / Rules)"]
    CLF -->|"FYI_Read or Cold_Outreach"| PLN["planner_node (LLM / Safety)"]
    CLF -->|"Scheduling / Action_Required / Urgent_Fire"| RES["researcher_node (pgvector RAG)"]
    RES --> PLN
    PLN --> END((END))
```

**Key State (`GraphState` in `backend/app/agent_state.py`):** `email_data`, `user_info`, `organization_id`, `acting_user_id`, `classification`, `category`, `urgency_score`, `short_summary`, `context`, `context_refs`, `context_status`, `degraded`, `command_package`.

---

## 5. Deployment Diagram (`deploy/docker-compose.prod.yml`)

```mermaid
flowchart TB
    Internet -->|"443 HTTPS"| Caddy["maileo_caddy (80, 443)"]
    Caddy -->|"deploy_maileo_internal"| API["maileo_backend (:8000)"]
    API <--> Redis["maileo_redis (AOF, internal only)"]
    Beat["maileo_beat"] --> Redis
    Redis --> Worker["maileo_worker (concurrency=1)"]
    API -->|"TLS sslmode=require"| Neon["Neon Serverless Postgres 18.7"]
    Worker -->|"TLS sslmode=require"| Neon
```

**Walkthrough:** In production, Redis is bound only to the internal Docker bridge (`deploy_maileo_internal`). Secrets live in `deploy/.env.prod` (never committed), and Caddy auto-provisions TLS certificates.
