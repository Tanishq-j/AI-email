# 01 — Project Overview

> **30-Second Summary:** Maileo solves email overload and brittle rule-based automation for teams. Instead of fragile keyword filters or unsafe auto-senders, it triages incoming emails with a 4-node LangGraph pipeline, grounds replies in encrypted company context (`pgvector` + `FastEmbed`), and stages every external action (Gmail, Calendar, Slack, Jira) behind human approval and at-most-once Celery execution.

---

## 1. The Problem & Solution (Plain English)
- **Before Maileo:** Busy teams receive hundreds of unstructured emails (outages, scheduling requests, client escalations, newsletters). Traditional `if/else` keyword filters break on phrasing variations, while naive "connect an LLM to my inbox" scripts risk hallucinating replies, leaking private tenant data, or sending duplicate emails when a webhook/worker retries.
- **The Solution:** Maileo connects to Gmail, Google Calendar, Slack, and Jira per organization. Incoming messages are queued safely (IDs only in Redis), classified by urgency and intent, enriched with private/org RAG context when needed, and turned into suggested drafts or action cards. **Humans approve outbound actions** (`HTTP 202` → Celery `actions` queue → `DirectExecutor`), while PostgreSQL Row-Level Security (`FORCE ROW LEVEL SECURITY`) guarantees Tenant A can never see Tenant B's data.

---

## 2. Core Features & Where They Live

| Feature | One-Line Description | Code Location |
| :--- | :--- | :--- |
| **Multi-Tenant Auth & RBAC** | Google OAuth sign-in, admin signup approval, JWT + refresh tokens, `ROUTE_POLICY` | `backend/app/auth.py`, `auth_routes.py`, `routes_policy.py` `[CODE]` |
| **Gmail & Webhook Ingestion** | Incremental `historyId` + 100-email backfill, `SKIP LOCKED` Beat polling, Slack/Jira webhooks | `backend/app/ingestion/gmail_poller.py`, `context/routes.py` `[CODE]` |
| **4-Node LangGraph Pipeline** | Identity → Classifier → conditional RAG Researcher → Planner + degraded safety | `backend/app/graph.py`, `backend/app/nodes/*.py` `[CODE]` |
| **Multi-Provider LLM Gateway** | Groq → Gemini (8.0s timeout) → OpenRouter failover with Redis RPM/RPD/429 cooldowns | `backend/app/ai/gateway.py`, `backend/app/ai/client.py` `[CODE]` |
| **Encrypted RAG Context Store** | `3200`-char chunking, `BAAI/bge-small-en-v1.5` (384d), `pgvector`, Fernet at rest | `backend/app/context/chunking.py`, `embedder.py`, `retrieval.py` `[CODE]` |
| **At-Most-Once Action Dispatch** | `DirectExecutor` for 6 wave-1 actions (Gmail/Calendar/Slack/Jira) + `outcome_unknown` sweeper | `backend/app/dispatch/executor.py`, `queue/tasks/actions.py` `[CODE]` |
| **Escalation Notifications** | Tiered ladders (`critical`/`high`/`medium`/`low`), quiet hours, critical bypass, dedupe | `backend/app/notifications/service.py`, `adapters/*.py` `[CODE]` |
| **Isolated Demo Mode** | Visitor sessions (`demo_sessions`) + `demo_outbound_allowlist` interception | `backend/app/demo_routes.py`, `frontend/src/components/DemoSandbox.jsx` `[CODE]` |
| **React / Vite Dashboard** | Intelligence Feed, Draft Hub, Connections, Context Memory, Admin Console | `frontend/src/components/*.jsx`, `contexts/AuthContext.jsx` `[CODE]` |

---

## 3. Tech Stack & Trade-offs

| Technology | Role | Why Chosen | Alternative | Trade-off |
| :--- | :--- | :--- | :--- | :--- |
| **FastAPI + Uvicorn** | Async REST API & OAuth/webhooks | Fast async I/O, Pydantic validation, auto OpenAPI `[CODE]` | Django / Flask | Lighter than Django; requires manual SQL/migrations `[INFERRED]` |
| **LangGraph** | 4-node agent workflow orchestration | Explicit state, conditional branching (skip RAG on FYI/Cold) `[CODE]` | Raw Python functions / CrewAI | Extra abstraction over 4 linear/conditional calls `[INFERRED]` |
| **PostgreSQL 18.7 + `pgvector`** | Primary DB + 384-dim vector store | ACID + `FORCE ROW LEVEL SECURITY` + vectors in one DB `[CONFIG]` | Pinecone / Qdrant + Postgres | Slightly slower at 100M+ vectors, saves RAM & sync complexity `[CONFIG]` |
| **FastEmbed (`BAAI/bge-small-en-v1.5`)** | Local ONNX 384-dim embeddings | ~158 MB RSS, $0 API cost, offline-baked in worker `[CONFIG]` | OpenAI `text-embedding-3-small` / PyTorch | English-focused; lower RAM than 474 MB PyTorch `[CONFIG]` |
| **Celery 5.4 + Redis 7 (AOF)** | 5-tier priority queue, locks, quotas | Mature retry/priority queues + atomic Redis locks `[CODE]` | RabbitMQ / Dramatiq / RQ | Redis is single-node in dev/e2-micro; AOF mitigates loss `[CONFIG]` |
| **DirectExecutor (`httpx`)** | Outbound Gmail/Calendar/Slack/Jira | Replaced n8n runtime, saving ~180–550 MB RAM on 1 GB VM `[CONFIG]` | n8n (`N8nExecutor`) | Less visual workflow editing; much lower RAM & latency `[CONFIG]` |
| **React 19 + Vite + Tailwind** | Frontend SPA | Fast HMR build (`~2s`), simple static hosting on Cloudflare Pages `[CONFIG]` | Next.js | Client-side SPA only (no SSR needed behind login) `[INFERRED]` |

---

## 4. Glossary (Key Terms)
1. **RLS (Row-Level Security):** PostgreSQL feature (`FORCE ROW LEVEL SECURITY`) that filters every query by `app.current_org_id` at the DB engine level.
2. **`maileo_app` vs `maileo_system`:** Restricted app DB role (`NOBYPASSRLS`) vs privileged background worker role (`BYPASSRLS`).
3. **Fernet (`MultiFernet`):** Symmetric authenticated encryption (AES-128-CBC + HMAC-SHA256) used for OAuth tokens and `content_enc`.
4. **FastEmbed:** Lightweight ONNX Runtime library for running embedding models locally without PyTorch.
5. **`pgvector` (`<=>`):** PostgreSQL extension storing `vector(384)` embeddings; `<=>` computes cosine distance.
6. **Transient vs Stored Mode:** Slack content is `transient` (300s in-memory only); Jira & private Gmail are `stored` (encrypted in Postgres).
7. **Idempotency Key:** Unique key (`(organization_id, idempotency_key)`) ensuring duplicate requests execute at most once.
8. **At-Most-Once Dispatch:** Marking `action_requests.status = 'dispatched'` *before* calling an external API so a worker crash never auto-retries a send.
9. **`outcome_unknown`:** State assigned by `sweep_stuck_work` when a `dispatched` action hangs > `STUCK_DISPATCH_MINUTES` (10 min).
10. **`SKIP LOCKED`:** PostgreSQL `SELECT ... FOR UPDATE SKIP LOCKED` used by `tick_gmail_polls` so concurrent Beat ticks never claim the same connection.
11. **Single-Flight Refresh:** Using a Redis `connection_lock` around OAuth token refresh so concurrent requests don't race on rotating refresh tokens (e.g. Atlassian).
12. **Fail Closed vs Fail Open:** Security controls (locks, OAuth state, rate limits) block requests if Redis is down (**fail closed**); caches (Calendar free/busy) return miss (**fail open**).
13. **Degraded Mode:** State when LLM calls fail and rules fallback runs (`degraded=True`), blocking automated outbound actions.
14. **Demo Allowlist:** `demo_outbound_allowlist` table + `DirectExecutor` guard redirecting non-allowlisted demo targets to the demo catch-all.
15. **Escalation Ladder:** Time-delayed notification sequence (`webpush`/`telegram` → `twilio_sms` → `twilio_voice`) with quiet hours and critical bypass.
