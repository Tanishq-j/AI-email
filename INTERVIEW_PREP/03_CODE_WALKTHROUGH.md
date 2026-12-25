# 03 — Code Walkthrough & "Where X Happens" Cheat Sheet

> **30-Second Summary:** A guided tour of `backend/app/` and `frontend/src/` in the exact order to read them fastest (12 core files), plus a quick-lookup table mapping common interview prompts ("where do you validate payloads?", "where is the retry logic?") to exact files and functions.

---

## 1. Folder Map
- `backend/app/`: FastAPI entry point (`main.py`), auth (`auth.py`, `auth_routes.py`), route policy (`routes_policy.py`), LangGraph (`graph.py`, `nodes/`), AI gateway (`ai/`), RAG (`context/`), broker/locks (`broker/`), ingestion (`ingestion/`), outbound dispatch (`dispatch/`), Celery queues (`queue/`), notifications (`notifications/`), retention (`retention/`), demo (`demo_routes.py`).
- `backend/migrations/`: SQL migrations `001`–`012`.
- `backend/tests/`: 15 spec test suites (`test_spec_*.py`) + `tests/context_eval/fixtures.jsonl`.
- `frontend/src/`: React 19 SPA (`App.jsx`, `contexts/AuthContext.jsx`, `hooks/useEmails.js`, `components/*.jsx`).
- `deploy/`: Production Docker Compose (`docker-compose.prod.yml`), `Caddyfile`, `redis.conf`, `.env.prod.example`.
- `docs/`: `AGENT_RULES.md`, `ops/*.md`, `security/*.md`, `compliance/*.md`, `verification/STATUS.md`.

---

## 2. Recommended 12-File Reading Path
1. `backend/app/main.py` — Lifespan, health probes, router mounts, `/drafts`, `/execute-draft/{id}`.
2. `backend/app/routes_policy.py` — Every route's security tier (`public` .. `webhook`).
3. `backend/app/database.py` — `get_db_connection(org_id)` (`maileo_app` RLS) vs `get_system_connection()`.
4. `backend/app/ingestion/gmail_poller.py` — `poll_gmail_connection` (`historyId` + 100-email backfill + `ON CONFLICT DO NOTHING`).
5. `backend/app/queue/tasks/pipeline.py` — `process_email` (fairness slot, `SENT`/self-sent guard, LangGraph call).
6. `backend/app/graph.py` & `nodes/*.py` — 4-node LangGraph + `should_research` + degraded safety policy.
7. `backend/app/ai/gateway.py` & `ai/client.py` — Groq/Gemini/OpenRouter failover, Redis quotas, Pydantic validation.
8. `backend/app/context/chunking.py`, `embedder.py`, `retrieval.py` — `3200`/400 chunking, FastEmbed 384d, `pgvector` ranking.
9. `backend/app/dispatch/executor.py` & `builders.py` — `DirectExecutor`, 6 wave-1 actions, demo allowlist guard.
10. `backend/app/queue/tasks/actions.py` & `maintenance.py` — At-most-once `dispatch_action`, `tick_gmail_polls`, `sweep_stuck_work`.
11. `backend/app/broker/locks.py` & `token_broker.py` — Distributed Redis locks & single-flight OAuth refresh.
12. `backend/app/notifications/service.py` — Ladders, quiet hours, critical bypass, dedupe, HMAC ack tokens.

---

## 3. "Show Me Where X Happens" Cheat Sheet

| Interview Prompt | Exact File & Function / Symbol |
| :--- | :--- |
| Where is the LangGraph graph defined? | `backend/app/graph.py` (`StateGraph(GraphState)`, `should_research`, `graph_app`) `[CODE]` |
| Where are LLM outputs validated with Pydantic? | `backend/app/ai/schemas.py` (`ClassificationOutput`, `PlannerOutput`) & `ai/client.py` (`complete_json`) `[CODE]` |
| Where is the Groq → Gemini → OpenRouter failover? | `backend/app/ai/gateway.py` (`LLMGateway.complete`, `PROVIDER_CONFIGS`) `[CODE]` |
| Where is chunking implemented? | `backend/app/context/chunking.py` (`clean_for_index`, `chunk_text`) `[CODE]` |
| Where are embeddings generated? | `backend/app/context/embedder.py` (`FastEmbedder`, `BAAI/bge-small-en-v1.5`) `[CODE]` |
| Where does pgvector retrieval & ranking happen? | `backend/app/context/retrieval.py` (`retrieve_context`, `format_results`) `[CODE]` |
| Where are Redis distributed locks implemented? | `backend/app/broker/locks.py` (`connection_lock`) `[CODE]` |
| Where is OAuth token refresh & single-flight locking? | `backend/app/broker/token_broker.py` (`get_valid_access_token`) `[CODE]` |
| Where is inbound email deduplication? | `backend/app/ingestion/gmail_poller.py` (`INSERT INTO ingested_messages ... ON CONFLICT DO NOTHING`) `[CODE]` |
| Where is at-most-once outbound dispatch? | `backend/app/queue/tasks/actions.py` (`dispatch_action` sets `status='dispatched'` before HTTP) `[CODE]` |
| Where are stuck actions recovered? | `backend/app/queue/tasks/maintenance.py` (`sweep_stuck_work`, `STUCK_DISPATCH_MINUTES`) `[CODE]` |
| Where is PostgreSQL RLS enforced? | `backend/app/database.py` (`get_db_connection(org_id)`), `migrations/007_hardening_security_and_rls.sql` `[CODE]` |
| Where is Slack webhook HMAC verification? | `backend/app/context/routes.py` (`slack_events_webhook`) `[CODE]` |
| Where is Demo Mode outbound allowlist checked? | `backend/app/dispatch/executor.py:146-178` & `backend/app/demo_routes.py` (`check_demo_outbound_allowlist`) `[CODE]` |
| Where are secrets scrubbed before LLM calls? | `backend/app/ai/redaction.py` (`redact_for_llm`) `[CODE]` |
