# Production Architecture Overview (Spec 06 §14)

**System:** Maileo AI Email Intelligence & Automation Platform  
**Target Environment:** Single GCP Compute Engine VM + Cloudflare Pages Edge

---

## 1. High-Level Architecture Diagram

```
[ User Browser / Client ]
      │
      ├── (HTTPS / Static Assets) ──> [ Cloudflare Pages ] (app.yourdomain.com)
      │                                       │
      └── (HTTPS API / OAuth) ───────────────┼──────────────────────────────┐
                                             │                              │
                                             ▼                              │
                                   [ GCP Firewall (UFW) ]                  │
                                   (Only Ports 80, 443 Open)                │
                                             │                              │
                                             ▼                              │
                                     [ Caddy Web Server ]                   │
                                     (api.yourdomain.com)                   │
                                             │ (Internal Proxy)             │
                                             ▼                              │
                                 [ FastAPI Backend (:8000) ]                │
                                       │                                    │
           ┌───────────────────────────┴─┐                                  │
           ▼                             ▼                                  │
    [ PostgreSQL 18 ]               [ Redis 7 ]                             │
    (pgvector, RLS)                 (AOF Broker)                            │
           ▲                             ▲                                  │
           │                             │                                  │
           └─────────────────────────────┼──────────────────────────────────┘
                                         ▼
                               [ Celery Worker & Beat ]
                               (Pipeline, Ingest, RAG)
```

---

## 2. Component Inventory

| Component | Technology | Role | Network Exposure |
| :--- | :--- | :--- | :--- |
| **Edge Frontend** | Cloudflare Pages (React / Vite) | Serves static SPA, privacy policy, and terms | Public HTTPS (`app.yourdomain.com`) |
| **Edge Ingress** | Caddy 2.8 (Alpine) | Reverse proxy, auto-TLS, rate-limiting, security headers | Public HTTPS (`api.yourdomain.com`) |
| **API Backend** | FastAPI / Uvicorn (Python 3.11) | REST endpoints, OAuth handling, JWT auth, RAG queries | Internal Docker network only |
| **Async Worker** | Celery 5.4 (Python 3.11) | Email ingestion, LLM execution, vector embedding, cleanup | Internal Docker network only |
| **Scheduler** | Celery Beat | Periodic tasks (Gmail sync, daily retention purge, heartbeat) | Internal Docker network only |
| **Primary Database**| Neon Serverless PostgreSQL 18 + pgvector | Persistent relational data, Row-Level Security, embeddings | External Neon (`sslmode=require`) |
| **Cache & Queue** | Redis 7 (Alpine, AOF) | Celery task broker, sliding rate-limits, deduplication locks | Internal Docker network only |

*(Note: Spec 02 §10 n8n workflow engine and Spec 06 n8n container sections are superseded by `DirectExecutor` per Spec 07 Option B / STOP B. The original single-agent 4-node flow is superseded by the 3-agent LangGraph Supervisor architecture below.)*

---

## 2.1 Multi-Agent Supervisor Architecture (Phases 1–6)

Maileo runs **one LangGraph `StateGraph` (`graph_app`)** using the supervisor pattern:
1. **Main Agent (Supervisor):** Owns top-level routing (`route_supervisor`), central drafting/triage (`identity_node`, `classification_node`, `researcher_node`, `planner_node`), and is the **sole owner of the human-approval gate** (`draft_replies` / `action_requests` / `DirectExecutor`).
2. **Platform/Integration Agent (`app/agents/platform_agent/`):** Owns external platform connectors (`SlackConnector`, `JiraConnector` via `PlatformConnector`), raw platform-fact memory in Redis (`platform:facts:*`, metadata only, no message bodies), untrusted-input sanitization (`<<<UNTRUSTED_CONTENT>>>` + control-spoof redaction), and approval-gated outbound preparation (`PreparedPlatformAction`). Never dispatches directly and never makes project/task judgments.
3. **Context/Project-Mapping Agent (`app/agents/context_agent/`):** Owns 3-way inbound classification (`legitimate_actionable` / `fyi_informational` / `spam_noise`), first-class `projects` auto-creation and semantic/explicit matching, `project_source_links`, and `tasks` / `schedule_items` derivation and status updates.

---

## 3. Defense-in-Depth Security Boundaries

1. **Port Restriction:** Only Caddy binds to host network interfaces (0.0.0.0:80, 0.0.0.0:443). Redis and backend/worker containers share an isolated internal bridge network (`maileo_internal`) with no host port bindings; Postgres is hosted externally on Neon (`sslmode=require`).
2. **PostgreSQL Row-Level Security (RLS):**
   - Application connections authenticate as `maileo_app` (`NOSUPERUSER, NOBYPASSRLS`).
   - Every tenant table enforces tenant isolation via `app.current_org_id`.
   - System/auth tables (`refresh_tokens`, `signup_requests`, `system_settings`) have zero privileges granted to `maileo_app`.
3. **Data Encryption at Rest:**
   - Free-text email contents, AI draft replies, and context documents are encrypted with `MultiFernet` (`enc:v1:<key_id>:<token>`).
   - Embeddings remain plaintext numeric vectors for SQL similarity operations.
4. **Append-Only Audit Trail:**
   - Database trigger blocks all `UPDATE` and `DELETE` queries on `audit_log`.
