# Maileo (SoMailer) — Independent Codebase & Implementation Audit

**Audit date:** 2026-11-03  
**Workspace:** `E:\AI-Email-Solution`  
**Auditor stance:** independent, code-first, skeptical of existing documentation.  
**Code changes made:** none.

**Verification legend**

| Mark | Meaning |
|---|---|
| **V-Code** | Verified by reading the cited source file/line. |
| **V-Run** | Verified by executing a command in this workspace (result recorded in Appendix A). |
| **U-Live** | Could not be verified against a running system (Docker/Postgres/Redis/n8n unavailable in this environment). |

> Important: existing reports (`README.md`, `MASTER_HANDOFF.md`, `TECHNICAL_DOCUMENTATION.md`, `new docs/MAILEO_FULL_AUDIT_REPORT.md`, etc.) were compared against code, not treated as sources of truth. Where they disagree with code, the code is reported.

---

## 1. Repository Map

### 1.1 Top-level tree (generated/dependency folders collapsed)

```
E:\AI-Email-Solution
├─ .agents/skills/email_intelligence.md      # Agent skill text (Gemini-era priority rules); not imported by app
├─ .venv/                                    # Python 3.11 environment at repo root (no PyJWT)
├─ backend/
│  ├─ app/
│  │  ├─ main.py                             # FastAPI app, endpoints, request-log middleware
│  │  ├─ graph.py                            # LangGraph StateGraph wiring (4 nodes)
│  │  ├─ agent_state.py                      # GraphState TypedDict
│  │  ├─ nodes/
│  │  │  ├─ identity_agent.py                # CSV registry lookup / sender classification
│  │  │  ├─ classifier_agent.py              # Groq Llama category + 0–100 urgency
│  │  │  ├─ researcher_agent.py              # pgvector policy RAG (MiniLM embeddings)
│  │  │  └─ planner_agent.py                 # Groq/rule-based n8n command package
│  │  ├─ dispatcher.py                       # Contract-envelope dispatch to n8n
│  │  ├─ contract.py                         # Pydantic request/response contract models
│  │  ├─ credential_broker.py                # OAuth token store/refresh/n8n provisioning
│  │  ├─ idempotency.py                      # idempotency_records read/write
│  │  ├─ auth.py                             # JWT create/verify, auth dependencies
│  │  ├─ auth_routes.py                      # Google OAuth login/refresh/logout/me
│  │  ├─ database.py                         # SQLAlchemy/Redis helpers (unused by main.py)
│  │  ├─ init_db.py                          # Base DDL for tasks/email_actions/drafts/profile
│  │  ├─ registry_loader.py                  # pandas CSV loader for user_registry.csv
│  │  ├─ vision_parser.py                    # Regex parser for Gemini vision text
│  │  ├─ seed_dashboard.py                   # Destructive 50-row mock-data seeder
│  │  └─ routers/monitor.py                  # Read-only escalation monitor router
│  ├─ data/user_registry.csv                 # Single-row corporate registry
│  ├─ migrations/
│  │  ├─ 001_multi_tenancy_foundation.sql    # Tenancy/broker/idempotency DDL
│  │  └─ 001_multi_tenancy_foundation.py     # Python version of the same migration
│  ├─ seed_rag.py                            # DROP/CREATE knowledge_base + 4 policy rows
│  ├─ seed_final_test.py                     # Ad-hoc draft seeder
│  ├─ seed_unique_drafts.py                  # Ad-hoc draft seeder
│  ├─ test_scheduling_e2e.py                 # Ad-hoc integration script
│  ├─ ~20 check_*/debug_*/inspect_*/repair_* scripts
│  ├─ boot.log, debug.log, debug_error.log, requests.log   # Tracked runtime logs
│  ├─ requirements.txt                       # 13 unpinned packages
│  ├─ .env                                   # 6 keys (see §4)
│  ├─ .gitignore                             # .env, venv, data
│  ├─ package-lock.json                      # Stray Node lockfile (no package.json here)
│  └─ venv/                                  # Python 3.11.0 project venv
├─ frontend/
│  ├─ src/
│  │  ├─ App.jsx                             # Public landing + /login + protected dashboard shell
│  │  ├─ main.jsx, index.css
│  │  ├─ components/                         # 16 components (details below)
│  │  ├─ contexts/AuthContext.jsx            # localStorage JWT + axios interceptor
│  │  ├─ hooks/useEmails.js                  # 5s polling of GET /process-email
│  │  └─ assets/
│  ├─ public/                                # favicon, icons, logo, Mail.png
│  ├─ package.json, package-lock.json, vite.config.js
│  ├─ .env                                   # only VITE_API_BASE_URL
│  ├─ .env.example                           # only VITE_GOOGLE_CLIENT_ID
│  ├─ node_modules/, dist/                   # installed deps / successful build output
│  └─ .gitignore
├─ n8n/
│  ├─ Vision Main Automation - FINAL FIX (3).json   # Gmail trigger → Gemini vision → POST /process-email
│  ├─ Migration Workflow.json                       # Gmail getAll(50) → POST /process-email
│  ├─ Post Urgent_Fire_v2.json                      # Urgent webhook → Slack/Jira/Twilio tiers
│  ├─ Master Meeting Controller.json                # meeting-logic webhook → calendar/drafting
│  ├─ Draft Execution.json                          # execute-draft webhook → Gmail send
│  └─ Copy of workflows/                            # 5 duplicate/alternate workflows + Reference.txt
├─ new docs/
│  ├─ maileo_audit_prompt.md                        # This audit's specification
│  ├─ maileo_spec_01_foundation_architecture (3).md # Tenancy/broker/contract spec
│  ├─ n8n_workflow_audit_report.md                  # Prior workflow audit
│  ├─ MAILEO_FULL_AUDIT_REPORT.md                   # Prior (Oct 28) audit, duplicate at root
│  ├─ new 2.txt                                     # Diary-style notes
│  └─ SoMailer_Updates_Diary.pdf
├─ reference/                                       # 1 MP4 + 2 WebP reference assets (not used by code)
├─ testing files/                                   # 18 standalone scripts + testing_guide.txt
├─ docker-compose.yml                               # Postgres(pgvector) + Redis only
├─ start_project.bat                                # Windows launcher (compose, n8n, uvicorn, vite)
├─ README.md, MASTER_HANDOFF.md, TECHNICAL_DOCUMENTATION.md,
│  PROJECT_ANALYSIS_REPORT.md, CONTINUATION_MAP.md, MAILEO_FULL_AUDIT_REPORT.md,
│  updates_diary.md, System_Readiness_Report.txt, testing_and_fixes_log.txt
└─ cleanup.py, cleanup_n8n_v2.py, fix_n8n.py, generate_n8n_v3.py,
   sent_history.json (2 B), simulation_db.json (14 B)
```

### 1.2 Top-level inventory

| Path | One-line purpose | Status |
|---|---|---|
| `.agents/skills/email_intelligence.md` | Skill description for an agent harness; references Gemini priority rules. | Not used by application code (V-Code). |
| `.venv/` | Root Python environment (3.11; lacks PyJWT). | Secondary/duplicate env. |
| `backend/` | FastAPI + LangGraph service, DB DDL, RAG seeding, scratch scripts. | Active. |
| `frontend/` | React 19 + Vite dashboard and public landing page. | Active; builds (V-Run). |
| `n8n/` | Exported n8n workflow JSON (ingress, escalation, scheduling, draft send). | Active conceptually; payload mismatch with backend. |
| `new docs/` | Specs and prior audit reports. | Documentation only. |
| `reference/` | Media reference files (MP4/WebP). | Unused by code. |
| `testing files/` | Standalone diagnostics/integration scripts. | Manual only; not CI. |
| `docker-compose.yml` | Defines `db` (ankane/pgvector:v0.5.1) and `redis` (redis:7-alpine). | No n8n service (V-Code). |
| `start_project.bat` | Starts compose, external `n8ncontainer`, uvicorn, Vite. | Assumes Docker + pre-existing n8n container. |
| `README.md` | Setup/architecture claims. | Several claims contradict code (see §2.4). |
| `MASTER_HANDOFF.md` | Handoff notes. | Partly stale (says RAG is mocked). |
| `TECHNICAL_DOCUMENTATION.md` | Architecture/ops description. | Partly stale/aspirational. |
| `PROJECT_ANALYSIS_REPORT.md`, `CONTINUATION_MAP.md` | Analysis/roadmap. | Documentation only. |
| `MAILEO_FULL_AUDIT_REPORT.md` | Prior audit (2026-10-28). | Broadly consistent; line numbers stale. |
| `updates_diary.md`, `new docs/new 2.txt` | Work-diary style notes. | Documentation only. |
| `System_Readiness_Report.txt`, `testing_and_fixes_log.txt` | Historical test/readiness logs. | Stale claims (e.g., RAG mocked, “production-ready”). |
| `cleanup.py`, `cleanup_n8n_v2.py`, `fix_n8n.py`, `generate_n8n_v3.py` | One-off maintenance/generation scripts. | Scratch; not invoked by app. |
| `sent_history.json`, `simulation_db.json` | Near-empty JSON stubs (2 B / 14 B). | Dead. |

### 1.3 Backend files

| File | Purpose | Used? |
|---|---|---|
| `backend/app/main.py` | FastAPI app, 15+ endpoints, CORS, request logging, Redis lock. | Yes (entrypoint). |
| `backend/app/graph.py` | Builds/compiles `graph_app` with 4 nodes and one conditional edge. | Yes. |
| `backend/app/agent_state.py` | `GraphState` TypedDict (9 keys). | Yes. |
| `backend/app/nodes/identity_agent.py` | Looks up receiver in CSV; sets `classification`/`user_info`. | Yes, but effectively no-op (§3.4). |
| `backend/app/nodes/classifier_agent.py` | Groq `llama-3.3-70b-versatile` strict-JSON classifier, 0–100 urgency. | Yes. |
| `backend/app/nodes/researcher_agent.py` | MiniLM embedding + pgvector top-2 policy query. | Yes. |
| `backend/app/nodes/planner_agent.py` | Groq JSON command package + rule fallback; injects mock IDs. | Yes. |
| `backend/app/dispatcher.py` | Builds `ContractRequest`, resolves credential, POSTs to n8n. | Yes, but blocked by credentials (§3.7). |
| `backend/app/contract.py` | Contract enums/models/parameter models. | Yes (dispatcher). |
| `backend/app/credential_broker.py` | Fernet token storage, refresh, n8n credential provisioning. | Yes; refresh is TODO. |
| `backend/app/idempotency.py` | Read/write `idempotency_records`. | Yes (dispatcher). |
| `backend/app/auth.py` | JWT helpers + `get_current_user`/`get_organization_id`; creates `refresh_tokens` on import. | Yes (import fails without PyJWT). |
| `backend/app/auth_routes.py` | `/auth/google/login`, `/auth/refresh`, `/auth/logout`, `/auth/me`. | Mounted; partly broken. |
| `backend/app/database.py` | SQLAlchemy engine + Redis helper. | **Not imported by app**; dead. |
| `backend/app/init_db.py` | Creates tasks/email_actions/draft_replies/user_profiles and seeds one profile. | Manual only. |
| `backend/app/registry_loader.py` | pandas CSV loader. | Yes (identity). |
| `backend/app/vision_parser.py` | Regex extraction of document type/dates/figures/actions from Gemini text. | Yes (GET /process-email). |
| `backend/app/seed_dashboard.py` | Deletes all `email_actions`, inserts 50 random mock rows. | Manual; destructive. |
| `backend/app/routers/monitor.py` | Read-only `/api/v1/monitor/escalations` and `/health`. | Mounted; unauthenticated. |
| `backend/migrations/*` | Tenancy/broker/idempotency schema + backfill. | Uncommitted; applied state U-Live. |
| `backend/seed_rag.py` | Drops/recreates `knowledge_base`, inserts 4 hardcoded policy embeddings. | Manual. |
| `backend/*.py` (other) | Debug/inspect/repair/seed scripts (e.g., `check_schema.py`, `trace_db.py`, `repair_cards.py`). | Scratch; not imported. |

### 1.4 Frontend files

| File | Purpose | Status |
|---|---|---|
| `src/App.jsx` | Routes `/`, `/login`, `/dashboard/*`; dashboard shell with tabs. | Active. |
| `src/main.jsx` | React root. | Active. |
| `src/contexts/AuthContext.jsx` | Login/logout/refresh, localStorage tokens, axios header/interceptor. | Active. |
| `src/components/ProtectedRoute.jsx` | Redirects unauthenticated users to `/login`. | Active. |
| `src/components/Login.jsx` | Google OAuth redirect + `?code` handling. | Active; unconfigured by default. |
| `src/components/AutomatedEmailHome.jsx` | Public marketing landing page. | Active (public). |
| `src/components/Sidebar.jsx` | Workspace navigation + settings/theme. | Active. |
| `src/components/IntelligenceFeed.jsx` | Email list from `useEmails`; classification filters. | Active. |
| `src/components/Drafts.jsx` | Draft/scheduled lists, edit/delete/execute/confirm. | Active. |
| `src/components/Analytics.jsx` | Recharts category/sender analytics. | Active; some hardcoded trends. |
| `src/components/EscalationMonitor.jsx` | Polls monitor endpoint. | Active; hardcoded base URL. |
| `src/components/PersonalSpace.jsx` | Profile settings UI. | Active; mock fallbacks. |
| `src/components/VisionArchive_Enhanced.jsx` | Renders structured vision cards. | Active. |
| `src/components/AssistantWidget.jsx` | Floating chatbot calling `/chat-assistant`. | Active; endpoint 500s. |
| `src/components/ScrollAnimation.jsx`, `ThemeContext.jsx` | UI helpers. | Active. |
| `src/components/CommandCenter.jsx` | Legacy system-health grid. | **Dead** (not imported by `App.jsx`). |
| `src/components/Dashboard.jsx` | Legacy email dashboard with mock fallback. | **Dead** (not imported). |
| `src/components/VisionArchive.jsx` | Legacy vision list. | **Dead** (superseded by `_Enhanced`). |
| `src/hooks/useEmails.js` | 5s polling hook. | Active. |

### 1.5 n8n workflows

| File | Purpose | Trigger | Used by backend? |
|---|---|---|---|
| `Vision Main Automation - FINAL FIX (3).json` | Gmail poll → route priority/blacklist/attachments → Gemini document analysis → `POST /process-email`. | Gmail trigger (every minute). | It calls the backend; backend does not reference this file. |
| `Migration Workflow.json` | Manual bulk backfill: Gmail `getAll` limit 50 → clean → `POST /process-email`. | Manual trigger. | Calls backend. |
| `Post Urgent_Fire_v2.json` | Webhook `c69bd0d4-…`; status switch + urgency tiers (≤50, 51–70, 71–85, >85) → Slack/Jira/Twilio; updates `email_actions`. | Webhook. | Target of `N8N_URGENT_WEBHOOK`. |
| `Master Meeting Controller.json` | Webhook `meeting-logic`; reads `user_profiles`, finds Google Calendar slots, creates/cancels events, generates drafts. | Webhook. | Target of `N8N_SCHEDULING_WEBHOOK`; also called directly by `Drafts.jsx`. |
| `Draft Execution.json` | Webhook `execute-draft`; Gmail send + mark draft/action executed. | Webhook. | Target of `/execute-draft/{id}`. |
| `n8n/Copy of workflows/*` | Alternate/duplicate versions (including a second Urgent workflow). | — | **Orphaned.** |

### 1.6 Active vs. dead / experimental

- **Active runtime path:** `main.py` → `graph.py` → 4 nodes → `dispatcher.py` → n8n; frontend `App.jsx` shell → feed/drafts/analytics/monitor/archive/settings.
- **Dead/legacy backend:** `database.py` (never imported), `seed_dashboard.py`, `init_db.py` beyond manual use, most `backend/*.py` diagnostics.
- **Dead/legacy frontend:** `CommandCenter.jsx`, `Dashboard.jsx`, `VisionArchive.jsx`.
- **Orphaned n8n:** everything under `n8n/Copy of workflows/`.
- **Not implemented anywhere:** OpenClaw, Notion/Teams/Outlook actions, IMAP/SMTP client, OCR library.

---

## 2. Tech Stack & Dependencies — As Actually Installed/Used

### 2.1 Runtime versions observed

| Component | Version / evidence | Mark |
|---|---|---|
| Python (backend venv) | 3.11.0 (MSC v.1933 64-bit) | V-Run |
| FastAPI | 0.135.3 | V-Run |
| Uvicorn | 0.44.0 | V-Run |
| LangGraph | 1.1.6 | V-Run |
| LangChain | 1.2.15 | V-Run |
| langchain-groq | 1.1.2 | V-Run |
| psycopg2-binary | 2.9.11 | V-Run |
| SQLAlchemy | 2.0.49 (only `database.py`) | V-Run |
| pandas / numpy | 3.0.2 / 2.4.4 | V-Run |
| redis-py | 7.4.0 | V-Run |
| requests / python-dotenv | 2.33.1 / 1.2.2 | V-Run |
| sentence-transformers / torch | 5.4.1 / 2.11.0 | V-Run |
| cryptography | 46.0.7 | V-Run |
| PyJWT (`jwt`) | **Not installed**; `importlib.util.find_spec("jwt")` → `False` | V-Run |
| Node / npm | 24.19.0 / 11.14.1 | V-Run |
| Vite (installed) | 8.0.7 (build output), declared `^8.0.4` | V-Run |
| React / react-dom | 19.2.4 | `package.json` |
| react-router-dom | 7.14.1 | `package.json` |
| axios / framer-motion / lucide-react / recharts | 1.15.0 / 12.38.0 / 1.8.0 / 3.8.1 | `package.json` |
| Tailwind CSS | 4.2.2 | `package.json` |
| PostgreSQL image | `ankane/pgvector:v0.5.1` | `docker-compose.yml:3` |
| Redis image | `redis:7-alpine` | `docker-compose.yml:15` |
| n8n | External container `n8ncontainer`; version unknown | `start_project.bat:13`; U-Live |

### 2.2 Backend dependencies: declared vs. actually importable

`backend/requirements.txt` contains exactly 13 **unpinned** lines: `fastapi, uvicorn, langchain, langgraph, langchain-groq, psycopg2-binary, sqlalchemy, pandas, python-dotenv, redis, requests, pyjwt, cryptography`.

| Package | In `requirements.txt` | Installed in `backend/venv` | Imported by code |
|---|---|---|---|
| `pyjwt` | Yes | **No** | `app/auth.py:16` → app cannot import |
| `sentence-transformers` | **No** | Yes | `nodes/researcher_agent.py:5`, `seed_rag.py:4` |
| `torch` | **No** | Yes | Transitive runtime requirement of sentence-transformers |
| `transformers` | **No** | Yes | Transitive |
| `numpy` | **No** | Yes | Transitive |
| `langchain-core` | **No** | Yes (transitive) | `classifier_agent.py:5`, `main.py:481` |

**Consequences (V-Run):** `python -c "import app.main"` fails with `ModuleNotFoundError: No module named 'jwt'`. A fresh `pip install -r requirements.txt` would install PyJWT but **not** `sentence-transformers`/`torch`, so `app.graph` would then fail importing `researcher_agent`. The README does add `pip install sentence-transformers` manually in Step 3, but `requirements.txt` alone is insufficient.

### 2.3 Frontend dependencies

- Declared ranges in `frontend/package.json`; installed tree exists (`node_modules/`), production build succeeds (`npm run build`, Vite 8.0.7, 2,754 modules, 890.18 kB JS / 66.37 kB CSS) — **V-Run**.
- `react-hot-toast`, `motion`, `@tailwindcss/vite`, ESLint 9 stack also present.
- Node lockfile exists for both `frontend/` and (stray) `backend/package-lock.json`.

### 2.4 Documented vs. actual stack/integration

| Claim in docs | Code reality | Evidence |
|---|---|---|
| `docker-compose up -d` starts “PostgreSQL, Redis, and n8n simultaneously” (README) | Compose defines only `db` and `redis`; n8n is an external container started separately. | `docker-compose.yml:1-24`; `start_project.bat:13` |
| `requirements.txt` is “heavyweight” and includes torch/transformers (README tree comment) | It contains 13 unpinned packages, no `sentence-transformers`/`torch`. | `backend/requirements.txt` |
| n8n handles “SMTP/IMAP connections” (TECHNICAL_DOCUMENTATION) | Workflows use Gmail trigger/node (Gmail API), not IMAP/SMTP. | `Vision Main Automation…json`, `Migration Workflow.json` |
| Text parsing uses Gemini (`.agents` skill, `vision_parser.py` docstring) | Text classification/planning uses Groq Llama 3.3 70B; Gemini is only used inside n8n for attachments. | `classifier_agent.py:17`, `planner_agent.py:97`, `Vision…json` (`googleGemini`) |
| Redis stores state/cache (README/TECHNICAL_DOCUMENTATION) | Redis is only a 300s mutex `lock:mail:{id}` in one endpoint; never used for agent state. | `main.py:57-62, 401-406` |
| RAG searches “past emails” (README) | It searches the `knowledge_base` policy table, not email history. | `researcher_agent.py:42-50`, `seed_rag.py:13-18` |
| Multi-tenant platform (Spec 01 / docs) | Auth/tenancy exists only partially; most endpoints are unscoped and/or unauthenticated. | `main.py` endpoints; `monitor.py:89-92` |
| “Production Ready” badge (README) | Backend cannot start in the checked-in venv; auth is unconfigured; dispatch always fails in a clean DB. | §3, §4 |

### 2.5 Explicit confirm/deny (as requested)

| Question | Verdict | Evidence |
|---|---|---|
| Is LangGraph actually used for orchestration? | **Yes.** | `graph.py:16-35` builds a `StateGraph`, adds 4 nodes, conditional edge, compiles `graph_app`; `main.py:125` invokes it. |
| Is LangChain used, and for what? | **Yes, narrowly.** | `ChatGroq` + `PromptTemplate` in `classifier_agent.py:4-5,17`; `ChatGroq` + message classes in `main.py:480-481,538,601-606`. |
| Is there an actual RAG pipeline? Which vector store/model? | **Yes, partial.** pgvector (`vector(384)`) + local `all-MiniLM-L6-v2`, cosine `<=>` top-2. No org filter, no ingestion pipeline. | `researcher_agent.py:9,42-50`; `seed_rag.py:26-44`; migration SQL:68 |
| Is Redis connected and used for state? | **Connected, but not used for state.** Only a mutex lock. | `main.py:57-62, 402-406` |
| Is n8n actually integrated? | **Yes at the HTTP level, but payload-incompatible.** 5 workflow files; 3 webhook targets configured. | `dispatcher.py:227-240`; `main.py:360`; `backend/.env`; workflow JSON |
| Is there any OpenClaw code? | **No.** Only mentions in docs/prompts. | Repo-wide search returned no code references. |

---

## 3. Feature-by-Feature Implementation Status

### 3.0 Status summary

| # | Feature | Status | One-line reason |
|---|---|---|---|
| 1 | Email ingestion + auth flow | **Partially implemented** | n8n Gmail trigger exists; Python has no mail client; OAuth is unconfigured and partly broken. |
| 2 | Email parsing / intent extraction | **Partially implemented** | Real Groq classifier with strict JSON; silent FYI fallback; no tests. |
| 3 | Calendar / scheduling automation | **Partially implemented, end-to-end blocked** | n8n slot logic exists; backend dispatcher cannot reach it; draft write-back fails. |
| 4 | Multi-agent architecture | **Partially implemented** | 4 LangGraph nodes, linear graph; identity is effectively a no-op. |
| 5 | RAG / context retrieval | **Partially implemented** | Real pgvector query over 4 policy rows; unscoped, no ingestion. |
| 6 | Redis usage | **Scaffolded only** | One lock key, never released; no state/queue/cache. |
| 7 | n8n orchestration | **Partially implemented / mismatched** | Files + webhooks exist; contract envelope does not match workflow `body.*` schema. |
| 8 | Attachment / multimodal | **Partially implemented** | Gemini node in n8n + regex parser; no OCR libs, no accuracy tests. |
| 9 | Urgency / priority scoring | **Implemented (heuristic), unvalidated** | LLM 0–100 + normalization + tier thresholds; no calibration/tests. |
| 10 | Confidence routing / HITL | **Partially implemented** | Draft staging + manual execute; no confidence-based routing. |
| 11 | Security / compliance | **Scaffolded / partial** | JWT + org scoping on some reads; most writes unscoped/unauth; weak defaults. |
| 12 | Error handling / retry / self-healing | **Minimal** | Broad `except` returning 200; no retries/backoff; idempotency key defeats itself. |
| 13 | Frontend / dashboard | **Partially implemented** | Real feed/drafts/monitor; mock/fallback data and hardcoded URLs elsewhere. |
| 14 | Tests | **Scaffolded only** | Standalone scripts, no pytest, require live stack/secrets; not runnable now. |

---

### 3.1 Email ingestion and auth flow — **Partially implemented**

**Ingestion (V-Code):**
- Live path is n8n, not Python: `Vision Main Automation - FINAL FIX (3).json` has a Gmail trigger (`Gmail Trigger1`, every minute) → `Switch` → optional `googleGemini` document analysis → HTTP node `FastAPI Gateway1` posting JSON to `http://host.docker.internal:8000/process-email` with `sender_email`, `subject`, `content`, `attachment_analysis`.
- Bulk path: `Migration Workflow.json` uses a Gmail node (`operation: getAll`, `limit: 50`, filter `is:inbox`) and posts the same four fields to `/process-email`.
- Python has **no** Gmail API, IMAP, SMTP, or MS Graph client. Grep of `backend/app` shows only the inbound `POST /process-email` handler (`main.py:75-200`).

**Auth (V-Code):**
- Backend implements Google OAuth code exchange (`auth_routes.py:52-191`), JWT access/refresh tokens (`auth.py:36-69`), and a `refresh_tokens` table created at import (`auth.py:232-263`).
- Frontend login starts Google OAuth with `VITE_GOOGLE_CLIENT_ID` (`Login.jsx:36-50`), handles `?code` on `/login`, then POSTs to `/auth/google/login` (`AuthContext.jsx:40-46`).
- **But:** `backend/.env` has no `GOOGLE_CLIENT_ID`/`GOOGLE_CLIENT_SECRET`; the route raises HTTP 500 when missing (`auth_routes.py:66-70`). `frontend/.env` has no `VITE_GOOGLE_CLIENT_ID`, so the button uses literal `YOUR_GOOGLE_CLIENT_ID` (`Login.jsx:38`).
- Redirect URI mismatch: frontend sends `window.location.origin + '/login'` (`Login.jsx:39`), backend defaults to `http://localhost:5173/auth/callback` (`auth_routes.py:36`). No `/auth/callback` route exists in `App.jsx` (`App.jsx:225-232`).
- `/auth/logout` and `/auth/me` use `Depends(verify_token)` (`auth_routes.py:285,305`) although `verify_token(token: str)` is not a FastAPI dependency (`auth.py:77`). FastAPI therefore treats `token` as a required **query parameter**; the frontend sends a JSON body instead (`AuthContext.jsx:70-72`) → 422.
- Tokens are stored in `localStorage` (`AuthContext.jsx:49-50`); no `state` parameter/PKCE in the OAuth redirect (`Login.jsx:42-48`).

**Status:** ingestion works only if n8n + Gmail credentials + backend are live; dashboard auth is non-functional out of the box.

---

### 3.2 Email parsing / intent extraction — **Partially implemented**

- Model: `ChatGroq(model="llama-3.3-70b-versatile", temperature=0)` (`classifier_agent.py:17`). Note `GROQ_MODEL` from `.env` is never read anywhere (grep).
- Prompt (`classifier_agent.py:21-51`) enforces one of 5 categories (`Urgent_Fire`, `Scheduling`, `Action_Required`, `FYI_Read`, `Cold_Outreach`), an integer 0–100 urgency, and a one-sentence summary; output must be raw JSON.
- Parsing: regex outer `{...}`, optional `ast.literal_eval` for single quotes, category normalization to the allowed list, and ×10 normalization if the model returns 0–10 (`classifier_agent.py:76-134`).
- Fallbacks: any LLM error returns `FYI_Read`, urgency `3` (`classifier_agent.py:87-93`); JSON parse error returns `FYI_Read`, urgency `1` (`classifier_agent.py:102-108`), which the later ×10 normalization turns into `10`. These are silent from the caller’s perspective.
- Output schema consumed by `main.py`: `category`, `urgency_score`, `short_summary` (`main.py:144-148`).
- Input is raw email text inserted directly into the prompt (`classifier_agent.py:44-46`); no sanitization or prompt-injection defense.

---

### 3.3 Calendar / scheduling automation — **Partially implemented; blocked end-to-end**

**What exists (V-Code):**
- DB fields: `email_actions.scheduling_status`, `scheduled_time`, `google_event_id` (`init_db.py:47-53`).
- Backend endpoints: `PUT /email-actions/{id}/scheduling` (`main.py:398`), `PATCH /email-actions/{id}/set-time` (`main.py:430`), `PATCH /email-actions/{id}/confirm` (`main.py:444`), `PUT /email-actions/{id}/ignore` (`main.py:464`), `GET /scheduled-emails` (`main.py:377`).
- n8n `Master Meeting Controller.json` contains real logic: `Get User Profile`, `Check Availability` (Google Calendar `getAll`), `3-Day Probe` (9:00–18:00 IST, 30-minute slots, busy checks, top 5), `Create Google Event`, `Confirm Backend` PATCH, `Delete Calendar Event`, cancel/reschedule switches, draft generation.
- Frontend confirm flow: `Drafts.jsx:51-71` PATCHes `set-time`, POSTs to `http://localhost:5678/webhook/meeting-logic` with `{email_action_id, action: "confirm", start_time, recipient}`, then POSTs `/execute-draft/{id}`.

**What is missing/broken (V-Code):**
- Backend dispatch path cannot reach n8n: `dispatch_command` requires a `platform_connections` row (`dispatcher.py:61-78`); no code seeds one; `refresh_token()` is a TODO returning `None` (`credential_broker.py:123-139`); `check_token_expiry` returns `True` when `token_expires_at` is `NULL` (`credential_broker.py:113-121`), so even a seeded row without expiry triggers the TODO refresh and fails.
- `_extract_parameters` sends `start_time: None` and `end_time: None` for calendar creation (`dispatcher.py:263-271`, TODO comments).
- n8n `Save Draft` POSTs to `http://host.docker.internal:8000/drafts` **without `recipient`** (`Master Meeting Controller.json`, `Save Draft` body params), but `DraftCreate.recipient` is required (`main.py:267-275`) → 422. It is also unauthenticated while `POST /drafts` now requires JWT (`main.py:300-301`) → 403.
- The n8n `Confirm Backend` PATCH to `/email-actions/{id}/confirm` is unauthenticated (`main.py:444`), so that hop can work even without auth.
- No timezone library; IST offset is hardcoded in n8n JS (`istOffset = 5.5`). No Outlook/Teams calendar support.

**U-Live:** Google Calendar credential IDs are hardcoded in the workflow (`86S7RvqQKlVN61Jw`); whether they resolve in the running n8n instance is unknown.

---

### 3.4 Multi-agent architecture — **Partially implemented (4 nodes, not autonomous agents)**

- `graph.py:16-35`: `identity_node` → `classification_node` → conditional (`should_research`) → `researcher_node` or directly `planner_node` → `END`. Exactly 4 nodes, one conditional edge.
- **Identity** (`identity_agent.py`): loads `backend/data/user_registry.csv` (one row: `exampletcj@gmail.com`), compares `receiver` against `corporate_email`, sets `classification` to `Individual` only if sender is manager or `is_1on1`; otherwise `Team`. `main.py:85` hardcodes `receiver = "user@corporate.com"`, so the lookup never matches → `user_info = {}` and `classification = "Team"` for every email.
- **Classifier**: real LLM classification/urgency (§3.2).
- **Researcher**: real pgvector query (§3.5), skipped for `FYI_Read`/`Cold_Outreach`.
- **Planner**: real Groq JSON generation with a rule-based fallback; injects hardcoded mock IDs (`mock_db_card_123`, `mock_mail_id_123`, `mock_draft_123`, `mock_event_123`) into every payload (`planner_agent.py:60-84, 121-148`), then `main.py:182-187` overwrites only `card_id`/`email_action_id` with the real DB row.
- There are no tool-calling agents, no inter-agent messaging, no memory/checkpointing, and no agent-level retries. “Multi-agent” here means “four sequential LangGraph nodes.”

---

### 3.5 RAG / context retrieval — **Partially implemented**

- Embedding model: `SentenceTransformer('all-MiniLM-L6-v2')`, 384 dimensions, loaded globally at import (`researcher_agent.py:8-12`). If loading fails, `embedder = None` and the node returns “System Offline…” (`:23-24`).
- Query: `SELECT content, 1 - (embedding <=> %s::vector) AS similarity FROM knowledge_base ORDER BY embedding <=> %s::vector LIMIT 2` (`researcher_agent.py:42-50`). No `organization_id` filter despite the column being added by migration (`001_multi_tenancy_foundation.sql:68`).
- What is embedded: only 4 hardcoded policy strings in `seed_rag.py:13-18` (meeting constraints, Project Alpha, escalation rules, client tone). No email/document ingestion, no chunking, no refresh job.
- `seed_rag.py:26-34` does `CREATE EXTENSION vector`, `DROP TABLE IF EXISTS knowledge_base`, then `CREATE TABLE … embedding vector(384)`. Re-running it destroys the `organization_id` column added by migration 001.
- `init_db.py` never creates `knowledge_base`; migration 001 runs `ALTER TABLE knowledge_base …` unconditionally (`:68,99,105`), so migration order matters (seed first, migrate second). `U-Live`: current DB state unknown.
- Results are concatenated with `[Score: x.xx]` and passed to the planner prompt as `Historical Context` (`planner_agent.py:40`).

---

### 3.6 Redis usage — **Scaffolded only**

- Connection: `redis.from_url(REDIS_URL, decode_responses=True)` at import, errors printed and ignored (`main.py:57-62`); duplicate helper in dead `database.py:24-28`.
- Only use: `PUT /email-actions/{id}/scheduling` checks `lock:mail:{id}`, then `setex(..., 300, "locked")` (`main.py:401-406`).
- The lock is never deleted or released; after one call the same email is blocked for 5 minutes.
- No queue, no agent state, no session store, no cache, no pub/sub. The endpoint that uses it is not called by the current frontend (frontend uses `/set-time` and `/confirm` instead).
- `REDIS_URL` is set in `backend/.env`; connection state U-Live.

---

### 3.7 n8n workflow orchestration — **Partially implemented; schema mismatch**

**Files present:** 5 primary workflows + 5 copies under `n8n/Copy of workflows/` (including a duplicate Urgent workflow with the same webhook path).

**What the backend targets (V-Code):**
- `N8N_URGENT_WEBHOOK` → `http://localhost:5678/webhook/c69bd0d4-a726-4c1c-a9a7-bf7a9337c32a` (matches `Post Urgent_Fire_v2.json`).
- `N8N_SCHEDULING_WEBHOOK` → `http://localhost:5678/webhook/meeting-logic` (matches `Master Meeting Controller.json`).
- `N8N_DRAFT_EXECUTION_URL` → default `http://localhost:5678/webhook/execute-draft` (matches `Draft Execution.json`).
- `dispatcher.py:227-240` selects the first two by category; `main.py:360` uses the third for `/execute-draft`.

**Critical mismatch (V-Code):**
- `dispatcher.py:97-129` sends a `ContractRequest` envelope: `contract_version`, `request_id`, `organization_id`, `request_type`, `action`, `platform`, `n8n_credential_id`, `idempotency_key`, `parameters`, `metadata`.
- The workflows read legacy top-level fields under `body`: `body.card_id`, `body.status`, `body.analysis.urgency_score`, `body.mail.*`, `body.action`, `body.email_action_id`, `body.start_time`, `body.recipient` (e.g., `Post Urgent_Fire_v2.json` switches; `Master Meeting Controller.json` `Edit Fields`/`3-Day Probe`/`Save Draft`; `Draft Execution.json` Gmail node).
- Nothing in the backend translates `parameters` back to those names. Therefore even if credentials succeeded, Urgent and Scheduling workflows would receive `undefined` routing fields.
- `Post Urgent_Fire_v2.json` also expects `body.status` (`resolved|escalated|false_positive`) to decide whether to escalate at all; the dispatcher never sends `status`.
- `Master Meeting Controller.json` expects `body.action` values `propose_times|confirm|reschedule|cancel`; the dispatcher sends `action: "create_calendar_event"`.

**Credential handling is not actually wired (V-Code):**
- Workflows reference fixed n8n credential IDs, e.g. `57onlUbW4pSOWEVy` (Postgres), `tkqRW2XjpfGRoeEd` (Gmail), `86S7RvqQKlVN61Jw` (Google Calendar), `A4HawA8XorXQ0Hpr` (Slack), `7Ml59y7ZCt8I2Yvn` (Jira), plus Twilio numbers/channel IDs hardcoded in `Post Urgent_Fire_v2.json`.
- The broker computes an `n8n_credential_id` and sends it in the envelope, but no workflow reads it; there is no dynamic credential node.
- `provision_n8n_credential` exists (`credential_broker.py:141-239`) and calls the n8n API, but it is unreachable unless a connection row exists and token refresh succeeds.

**Other workflow issues:**
- `Vision Main Automation` switch compares against hardcoded `priority@example.com` / `blacklist@example.com`.
- `Draft Execution` updates `email_actions` using matching column `id` from the webhook body (the draft row), not `email_action_id` (`Draft Execution.json`, `Mark Action Executed`); likely updates the wrong row or none.
- No Notion, Teams, or Outlook workflows exist.

**U-Live:** n8n container state, imported workflow versions, and credential validity are unknown (Docker CLI unavailable).

---

### 3.8 Attachment / multimodal (“Vision Archive”) — **Partially implemented**

- Actual analysis happens in n8n, not Python: `Analyze document1` is `@n8n/n8n-nodes-langchain.googleGemini`, `resource: document`, model `models/gemini-flash-latest`, input binary `attachment_0`, with a Chain-of-Thought prompt asking for document type, key intelligence, dates, figures, requested action (`Vision Main Automation - FINAL FIX (3).json`).
- The result is sent to the backend as `attachment_analysis`; the same Gemini text is also used as `content` when an attachment exists (HTTP node expression), so the email body is replaced by the analysis for those emails.
- Python side is a **parser only**: `vision_parser.py` uses regexes to extract `document_type`, `key_intelligence`, `critical_dates`, `financial_figures`, `requested_action` from the text (`:10-137`); `format_vision_card` shapes it for the UI; `GET /process-email` calls both (`main.py:226-229`).
- No OCR/PDF library is imported (no `pytesseract`, `pdfplumber`, `PyPDF2`, etc.). No accuracy tests or fixtures; `testing files/test_gemini.py` is a bare connectivity probe. `testing files/simulate_vision.py` sends a fake text payload, not an image.
- Attachments are handled only when n8n’s Gmail trigger downloads them (`downloadAttachments: true`); no Python fallback.

---

### 3.9 Urgency / priority scoring — **Implemented as a heuristic; unvalidated**

- Classifier prompt defines a 0–100 scale with bands (0–20 low … 96–100 catastrophic) (`classifier_agent.py:29-35`).
- Post-processing coerces to int, multiplies by 10 if `≤10`, caps at 100 only on the `>10` branch, and stores `urgency_score` (`classifier_agent.py:123-140`).
- **Normalization bug:** the `≤10` heuristic cannot distinguish “old 0–10 scale” from a legitimate low 0–100 score. A genuine score of `10` becomes `100`; `3` becomes `30`. There is also no lower clamp (negative values pass through).
- `main.py` treats the classifier value as authoritative and overwrites the planner’s value (`main.py:134-153`; `planner_agent.py:151-175`).
- Persisted in `email_actions.payload.urgency_score` and in `payload.analysis.urgency_score` (`main.py:143-153`).
- n8n tiers: `≤50` Tier 1, `51–70` Tier 2, `71–85` Tier 3, `>85` Tier 4 (`Post Urgent_Fire_v2.json`, `Urgency Tier Switch`). These are unreachable via the dispatcher because of the payload mismatch (§3.7).
- No calibration dataset, no unit tests, no evaluation; LLM failures are silently forced to `FYI_Read` with urgency `3` (exception path, `classifier_agent.py:87-93`) or `1`→`10` (JSON-parse path, `:100-108` + ×10), so failures are indistinguishable from low-priority mail.

---

### 3.10 Confidence-based routing / human-in-the-loop — **Partially implemented**

- HITL exists in the form of draft staging: drafts are inserted with `status DEFAULT 'Pending'` (`init_db.py:66`), listed only when `status = 'Pending'` (`main.py:290`), and require a user action (`POST /execute-draft/{id}`) to send (`main.py:347-375`; `Drafts.jsx:45-79`).
- There is **no confidence score**: `dispatcher.py:106` puts `confidence_score` in metadata but sources it from `payload.analysis.urgency_score` (urgency, not confidence). No routing thresholds, no auto-approve/auto-send, no reviewer assignment.
- Approval is not audited beyond `draft_replies.status`; no approver identity/timestamp columns.
- `POST /execute-draft` marks the draft `Executed` even when the n8n call fails (`main.py:362-369` only prints the error), so the UI can report success without a send.

---

### 3.11 Security / compliance — **Scaffolded / partial**

| Control | State | Evidence |
|---|---|---|
| JWT auth | Implemented but default secret | `auth.py:26` (`your-secret-key-change-in-production`) |
| Org scoping | Applied to `GET /process-email`, `GET/POST /drafts`, `/user-profile` | `main.py:203,285,301,490,508` |
| Org scoping gaps | `PUT/DELETE /drafts`, `/execute-draft`, `/scheduled-emails`, all `/email-actions/*`, `/chat-assistant`, monitor | `main.py:318-476,531`; `monitor.py:56-92` |
| Ingress auth | None on `POST /process-email`; uses `slug='default'` | `main.py:94-106,157-160` |
| Token encryption at rest | Fernet, but ephemeral key if env missing; key regenerated per process | `credential_broker.py:35-41` |
| Refresh-token storage | SHA-256 hash + DB table created at import | `auth.py:72-74,232-263` |
| OAuth CSRF | No `state`/PKCE | `Login.jsx:42-48` |
| Token storage (client) | `localStorage` (XSS-exposed) | `AuthContext.jsx:49-50` |
| Input sanitization | None; raw email text goes into LLM prompts | `classifier_agent.py:44-46`, `planner_agent.py:32-40` |
| SQL injection | Parameterized queries throughout | e.g., `main.py:306-308`, `monitor.py:71-94` |
| Request logging | Logs full URL incl. query string to tracked `requests.log`; no rotation | `main.py:24-35` |
| Rate limiting / RLS | Absent | grep/repo |
| Audit logging | Only credential provisioning log + draft status | `credential_broker.py:269-308` |

---

### 3.12 Error handling / retry / self-healing — **Minimal**

- Pervasive `try/except` returns HTTP 200 with `{"status":"error", ...}` (e.g., `main.py:312-316, 326-330, 340-344, 371-375`), so clients cannot distinguish success from failure by status code.
- `GET /process-email` returns `{"emails": []}` with 200 on DB error (`main.py:261-263`); `GET /scheduled-emails` does the same (`:390-394`).
- `dispatch_command` has one 30s `requests.post`, no retry/backoff/circuit breaker (`dispatcher.py:124-129`); timeouts/HTTP errors are mapped to error codes but not retried.
- Background dispatch exceptions are not surfaced to the caller (`main.py:194`).
- Idempotency exists (`idempotency.py`) but the key is `sha256(f"{request_id}:{action}:{org}")` where `request_id` is freshly generated per call (`dispatcher.py:60, 283-295`) → retries always produce a new key; it cannot dedupe retries.
- `ContractResponse` construction itself raises on the failure path: `error.platform_raw_error` is `None` but the model types it as `str` (`contract.py:120`; `dispatcher.py:69-77`). **V-Run:** `pydantic.ValidationError: error.platform_raw_error Input should be a valid string`.
- No dead-letter queue, no replay, no health-based fallback.

---

### 3.13 Frontend / dashboard — **Partially implemented**

**Real backend data (V-Code):**
- `useEmails.js:5,16` polls `GET /process-email` every 5s; `IntelligenceFeed`, `Analytics`, `VisionArchive_Enhanced`, `PersonalSpace` consume it.
- `Drafts.jsx` fetches `/drafts` + `/scheduled-emails` every 15s (`:22-43`), and calls edit/delete/ignore/execute/set-time/confirm endpoints.
- `EscalationMonitor.jsx` polls `/api/v1/monitor/escalations?limit=15` every 12s.
- `PersonalSpace.jsx` GET/POSTs `/user-profile`.

**Mock/hardcoded/stale:**
- `PersonalSpace.jsx:11-16` starts with a mock profile (`Michael Jack`, etc.); on save failure it still shows “Saved” (`:46-50`).
- `Analytics.jsx:180-208` hardcodes trend percentages (`1.2%`, `0.9%`, `0.5%`, `0.7%`); “rising” compares `emails.slice(0,25)` vs `slice(25,50)` (`:103-104`), which is recent-vs-older, not relationship growth.
- `Login.jsx:38` falls back to `YOUR_GOOGLE_CLIENT_ID`; `AuthContext.jsx:42`, `PersonalSpace.jsx:7`, `EscalationMonitor.jsx:10` hardcode `http://127.0.0.1:8000`; `Drafts.jsx:52` hardcodes `http://localhost:5678/webhook/meeting-logic`.
- `Drafts.jsx:266-273` renders `suggested_slots`, but no DDL creates that column (§5.4), so it is always empty.
- `EscalationMonitor.jsx:23` maps status `flagated_high`, matching the same misspelling written by n8n’s `Prepare flagated_high` node. The two files agree, but the status vocabulary (`critical_escalation`, `flagated_high`, `flagged_medium`, `flagged_low`, `resolved`, `false_positive`) is defined only inside n8n/UI and is not validated or documented by the backend.
- Dead components: `CommandCenter.jsx`, `Dashboard.jsx`, `VisionArchive.jsx` (not imported by `App.jsx`).
- Public landing page (`AutomatedEmailHome`) is reachable; `/dashboard/*` is wrapped in `ProtectedRoute` (`App.jsx:227-231`), so without a working login the dashboard is inaccessible.
- Build is clean apart from a >500 kB chunk-size warning (**V-Run**).

---

### 3.14 Tests — **Scaffolded only**

- Location: `testing files/` — 19 files: 17 Python scripts (`atomic_test.py`, `discovery_test.py`, `simulate_email.py`, `simulate_vision.py`, `test_action_flows.py`, `test_chat.py`, `test_connections.py`, `test_endpoint.py`, `test_gemini.py`, `test_lifecycle.py`, `test_rag.py`, `test_somailer.py`, `test_tier1..4_urgent_fire.py`, `trigger_meeting_proposal.py`), `tester_patch.js`, and `testing_guide.txt`.
- These are executable scripts, not a test framework: no `pytest` installed (`V-Run`), no fixtures, no CI config found.
- Most require live services and secrets (`requests.post` to localhost:8000/n8n; `psycopg2.connect`; Groq/Gemini keys). The tier scripts contain real `assert`s (e.g., `test_tier1_urgent_fire.py:53-56`) but assert on a live pipeline.
- **Current runnability:** backend cannot import (`jwt` missing), Docker/Postgres/Redis/n8n are unavailable here, so none of these were executed successfully. `compileall` passes (syntax only) — **V-Run**.

---

## 4. Configuration & Environment

### 4.1 Environment variables

**Backend `backend/.env` (actual keys present; values not reproduced):** `GROQ_API_KEY`, `GROQ_MODEL`, `DATABASE_URL`, `REDIS_URL`, `N8N_URGENT_WEBHOOK`, `N8N_SCHEDULING_WEBHOOK`.

| Variable | Read at | Required for | If missing / fallback |
|---|---|---|---|
| `GROQ_API_KEY` | `classifier_agent.py:14`, `planner_agent.py:20`, `main.py:537` | Classification, planning, chat | Classifier returns FYI/urgency 3; planner uses rule fallback; chat errors (`main.py:619-620`) |
| `GROQ_MODEL` | **Never read** (grep) | — | Hardcoded `llama-3.3-70b-versatile` everywhere |
| `DATABASE_URL` | `main.py:64`, `auth.py:31`, `auth_routes.py:31`, `credential_broker.py:27`, `idempotency.py:20`, `monitor.py:22`, `database.py:11`, `seed_rag.py:11`, `init_db.py:9`, migration:23 | All DB access | Falls back to `postgresql://user:password@127.0.0.1:5432/email_intelligence` (coincidentally matches local compose) |
| `REDIS_URL` | `main.py:60`, `database.py:25` | Redis lock | Falls back to `redis://localhost:6379/0`; connection errors ignored |
| `N8N_URGENT_WEBHOOK` | `dispatcher.py:236` | Urgent dispatch | Falls back to `N8N_WEBHOOK_URL`/`/webhook/general` |
| `N8N_SCHEDULING_WEBHOOK` | `dispatcher.py:238` | Scheduling dispatch | Same |
| `N8N_DRAFT_EXECUTION_URL` | `main.py:360` | Draft send | Falls back to `http://localhost:5678/webhook/execute-draft` |
| `N8N_WEBHOOK_URL` | `dispatcher.py:233` | Generic fallback | `http://localhost:5678/webhook/general` |
| `N8N_API_KEY` | `credential_broker.py:28` | n8n credential provisioning | **Not set** → API call unauthorized; broker returns `None` |
| `N8N_API_BASE_URL` | `credential_broker.py:29` | n8n API | `http://localhost:5678/api/v1` |
| `TOKEN_ENCRYPTION_KEY` | `credential_broker.py:30` | Stable token encryption | **Not set** → new Fernet key each process (`:36-41`); stored tokens undecryptable after restart |
| `JWT_SECRET_KEY` | `auth.py:26` | JWT signing | **Not set** → hardcoded public default |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | `auth_routes.py:34-35` | Google OAuth | **Not set** → `/auth/google/login` 500 (`:66-70`) |
| `GOOGLE_REDIRECT_URI` | `auth_routes.py:36` | OAuth code exchange | Default `http://localhost:5173/auth/callback` (frontend uses `/login`) |
| `SLACK_DEFAULT_CHANNEL` | `dispatcher.py:275` | Slack fallback | `#general` |

**Frontend:**

| Variable | Where | State |
|---|---|---|
| `VITE_API_BASE_URL` | `frontend/.env` = `http://localhost:8000` | Used in `useEmails.js:4`, `AssistantWidget.jsx:10`, `Drafts.jsx:12`; **not** used in `AuthContext.jsx:42`, `PersonalSpace.jsx:7`, `EscalationMonitor.jsx:10` |
| `VITE_GOOGLE_CLIENT_ID` | Only in `frontend/.env.example` | **Not set** in `.env`; `Login.jsx:38` falls back to `YOUR_GOOGLE_CLIENT_ID` |

**Import-order issue (V-Code):** `main.py` imports `app.auth_routes`, `app.auth`, `app.dispatcher` (→ `credential_broker`, `idempotency`), and `app.routers.monitor` at lines 11-17, **before** `load_dotenv()` at line 20. Those modules read `DATABASE_URL`/`JWT_SECRET_KEY`/`N8N_API_KEY` at import. Locally the fallback DB URL happens to match `.env`, masking the bug; any non-default `.env` value is ignored by those modules.

### 4.2 How the app is run locally — documented vs. actual

| Step | Documented command | Actual result in this workspace |
|---|---|---|
| Infrastructure | `docker-compose up -d` (README) | Docker CLI is **not installed/available** here (`docker: term not recognized`); compose defines only `db` + `redis`; n8n is not in compose (V-Run). |
| n8n | README implies compose; `start_project.bat` uses `docker start n8ncontainer` | Assumes a pre-existing external container; **U-Live**. |
| Backend venv | `python -m venv venv`; `pip install -r requirements.txt`; `pip install sentence-transformers` | Current `backend/venv` has Python 3.11.0 but **not PyJWT**; requirements not fully applied (V-Run). |
| RAG seed | `python seed_rag.py` | Requires live Postgres + model download; **U-Live**. |
| Backend start | `python -m uvicorn app.main:app --host 0.0.0.0 --port 8000` | **Fails at import:** `ModuleNotFoundError: No module named 'jwt'` (V-Run). |
| Migration | `python -m migrations.001_multi_tenancy_foundation` (docstring) | Not run; applied state **U-Live**. SQL variant requires `knowledge_base` to pre-exist. |
| Frontend | `npm install`; `npm run dev` | Build succeeds (`npm run build`); dev server not started. |
| Root launcher | `start_project.bat` | Runs compose, `docker start n8ncontainer`, uvicorn, `npm run dev` in separate windows; will hit the same backend import failure. |

### 4.3 Docker / deployment state

- `docker-compose.yml`: Postgres `ankane/pgvector:v0.5.1` (5432, volume `postgres_data`) and Redis `redis:7-alpine` (6379, volume `redis_data`). No n8n, no backend, no frontend, no healthchecks, no network definition.
- No Dockerfile for backend/frontend. No reverse proxy, TLS, secrets manager, or CI/CD config found.
- `start_project.bat` hardcodes `e:\AI-Email-Solution` paths and Windows `cmd`/venv activation.
- Container/DB live state **U-Live** due to missing Docker CLI.

---

## 5. Data Models & Schemas

### 5.1 Pydantic models (FastAPI)

| Model | File:line | Fields |
|---|---|---|
| `EmailInput` | `main.py:67-73` | `sender_email: str`, `subject: str`, `content: str`, `is_1on1: bool=False`, `attachment_analysis: str=""`, `received_at: str|None=None` |
| `DraftCreate` | `main.py:267-275` | `email_action_id: int|None`, `content: str`, `recipient: str`, `subject: str`, `type: str`, `tags: List[str]=[]`, `reasoning: str|None`, `suggested_slots: List[str]=[]` |
| `DraftUpdate` | `main.py:277-278` | `content: str` |
| `SchedulingUpdate` | `main.py:280-282` | `status: str`, `scheduled_time: str|None` |
| `ConfirmUpdate` | `main.py:423-425` | `google_event_id: str`, `scheduled_time: str|None` |
| `TimeUpdate` | `main.py:427-428` | `scheduled_time: str` |
| `UserProfile` | `main.py:483-487` | `name`, `tone_preference`, `signature`, `daily_goal` |
| `ChatRequest` | `main.py:526-529` | `message: str`, `page_context: str`, `history: List[Dict[str,str]]` |
| `GoogleAuthRequest` | `auth_routes.py:39-41` | `code: str` |
| `AuthResponse` | `auth_routes.py:44-49` | `access_token`, `refresh_token`, `user: dict`, `organization: dict` |
| `RefreshTokenRequest` | `auth_routes.py:194-196` | `refresh_token: str` |
| `EscalationRecord` | `monitor.py:29-38` | `id`, `scheduling_status`, `urgency_score`, `summary`, `subject`, `sender_email`, `classification`, `created_at` |
| `EscalationsResponse` | `monitor.py:39-41` | `count`, `escalations` |
| `ContractRequest` | `contract.py:67-82` | `contract_version`, `request_id`, `organization_id`, `request_type`, `action`, `platform`, `n8n_credential_id`, `idempotency_key`, `parameters`, `metadata` |
| `ContractResponse` | `contract.py:110-121` | `contract_version`, `request_id`, `status`, `external_ids`, `error: Dict[str,str]|None`, `executed_at` |
| Parameter models | `contract.py:157-191` | `SendEmailParameters`, `CreateCalendarEventParameters`, `QueryCalendarFreebusyParameters`, `PostJiraTicketParameters`, `PostSlackMessageParameters` (defined but **not used** by dispatcher) |

### 5.2 LangGraph state

`GraphState` (`agent_state.py:3-11`): `email_data`, `user_info`, `classification`, `category`, `urgency_score`, `short_summary`, `context`, `command_package`. It is a `TypedDict`; `main.py:113` calls it as a dict factory, which works at runtime but gives no validation. `confidence`, `organization_id`, and `user_id` are absent from the state.

### 5.3 Database tables (as defined in repo DDL)

| Table | Columns | Created by |
|---|---|---|
| `tasks` | `id`, `summary`, `sender`, `due_date`, `created_at` | `init_db.py:21-29` |
| `email_actions` | `id`, `payload JSONB`, `email_received_at`, `created_at`, `scheduling_status`, `scheduled_time`, `google_event_id UNIQUE`, `organization_id UUID` | `init_db.py:32-53`; migration SQL:66 |
| `draft_replies` | `id`, `email_action_id`, `content`, `recipient`, `subject`, `type`, `tags TEXT[]`, `reasoning`, `status`, `created_at`, `organization_id`; **`suggested_slots` is referenced but never created** | `init_db.py:56-73`; migration SQL:67 |
| `user_profiles` | `id`, `name`, `tone_preference`, `signature`, `daily_goal`, `updated_at`, `organization_id`, `user_id` | `init_db.py:76-85`; migration SQL:69-70 |
| `organizations` | `id UUID`, `name`, `slug UNIQUE`, `plan_tier`, `status`, `created_at` | migration SQL:5-12 |
| `users` | `id UUID`, `organization_id`, `email`, `full_name`, `google_subject_id UNIQUE`, `role`, `created_at`, `last_login_at`, `UNIQUE(org,email)` | migration SQL:15-25 |
| `platform_connections` | `id`, `organization_id`, `platform`, `n8n_credential_id`, `encrypted_access_token BYTEA`, `encrypted_refresh_token BYTEA`, `token_expires_at`, `scopes_granted`, `connected_by_user_id`, `status`, `last_refreshed_at`, `created_at`, `updated_at`, `UNIQUE(org,platform)` | migration SQL:28-43 |
| `credential_provisioning_log` | `id`, `platform_connection_id`, `action`, `n8n_credential_id`, `triggered_by_request_id`, `error_detail`, `created_at` | migration SQL:46-54 |
| `idempotency_records` | `idempotency_key PK`, `request_id`, `status`, `result JSONB`, `created_at` | migration SQL:57-63 |
| `refresh_tokens` | `id`, `user_id UUID FK users`, `token_hash`, `expires_at`, `created_at`, `UNIQUE(user_id,token_hash)` | `auth.py:232-247` (DDL at import) |
| `knowledge_base` | `id`, `content`, `embedding vector(384)`, `organization_id` (added by migration) | `seed_rag.py:28-34`; migration SQL:68 |

**Migration/backfill:** migration 001 inserts a `default` organization and a `tanishq@example.com` owner user, backfills `organization_id`, then sets `NOT NULL` on `email_actions`, `draft_replies`, `knowledge_base`, `user_profiles.organization_id` and `user_profiles.user_id` (`001_multi_tenancy_foundation.sql:72-108`). The Python and SQL variants duplicate the same logic; neither is invoked automatically by the app.

### 5.4 Schema inconsistencies (V-Code)

| Inconsistency | Evidence | Effect |
|---|---|---|
| `draft_replies.suggested_slots` queried/inserted but no DDL creates it | `main.py:306-308`; grep shows no `ADD COLUMN suggested_slots` | `POST /drafts` fails with “column does not exist”; UI slot buttons never render (`Drafts.jsx:266`) |
| `draft_replies.organization_id`/`user_profiles.user_id` only exist after migration | `main.py:290,306,496,516`; migration SQL:67,70 | Endpoints fail on a DB built only by `init_db.py` |
| `email_actions.organization_id` only exists after migration | `main.py:164-170,212` | Inserts/queries fail before migration; endpoint still returns success |
| `seed_dashboard.py` inserts without `organization_id` after migration sets `NOT NULL` | `seed_dashboard.py:67-69`; migration SQL:103 | Seeder fails in a migrated DB (and deletes all real rows first) |
| `classification` vocabulary mismatch | Classifier allows 5 categories (`classifier_agent.py:112`); `seed_dashboard.py:31` includes `Individual`; `IntelligenceFeed` config includes `Individual` | Unknown value in UI/analytics; not produced by the live classifier |
| `scheduling_status` vocabulary is inconsistent | Backend uses `New/Confirmed/Ignored/Executed`; n8n writes `critical_escalation/flagged_high/flagged_medium/flagged_low/resolved/false_positive`; UI maps `flagated_high` typo | Monitor/draft filters can miss rows |
| Contract error schema rejects `None` | `contract.py:120` (`Dict[str,str]`), `dispatcher.py:74-76` (`platform_raw_error: None`) | **V-Run ValidationError** on the credential-failure path |
| Contract envelope vs. n8n `body.*` fields | `dispatcher.py:97-129` vs workflow switches/expressions | Workflows receive `undefined` for `status`, `card_id`, `analysis`, `mail`, `action`, etc. |
| `payload` may be JSONB dict or text | `main.py:220-223` treats as dict; `main.py:554-559` handles both | Inconsistent handling; rows with text payload are skipped by the dashboard but parsed by chat |
| `email_action_id` vs draft `id` in n8n update | `Draft Execution.json` `Mark Action Executed` matches on `id` from webhook body | Likely updates the wrong `email_actions` row |
| `ContractRequest.parameters` is untyped `Dict` | `contract.py:81`; parameter models unused | No validation that `start_time`/`end_time` are non-null, etc. |

---

## 6. Known Issues, Gaps, and Technical Debt

### 6.1 Blocking / high severity

| ID | Issue | Evidence | Impact |
|---|---|---|---|
| B-01 | Backend cannot start in the checked-in venv: `jwt` not installed | `V-Run`: `ModuleNotFoundError: No module named 'jwt'`; `auth.py:16` | No API, no auth, no dashboard |
| B-02 | Credential broker has no usable path: no seeded `platform_connections`, `refresh_token()` TODO, `check_token_expiry` true when null | `dispatcher.py:61-78`; `credential_broker.py:113-139, 329-372` | Every action returns/raises before reaching n8n |
| B-03 | Failure path raises Pydantic `ValidationError` | `dispatcher.py:69-77`; `contract.py:120`; **V-Run** | Background task crashes; no `AUTH_EXPIRED` response |
| B-04 | n8n payload schema mismatch | §3.7; workflow `body.*` expressions | Urgent/scheduling workflows cannot route correctly |
| B-05 | `Master Meeting Controller` saves drafts without `recipient` and without auth | `Save Draft` node; `main.py:267-275,300-301` | 422/403; scheduling draft never persists |
| B-06 | `Depends(verify_token)` misuse | `auth_routes.py:285,305`; `auth.py:77` | `/auth/logout`, `/auth/me` return 422 |
| B-07 | OAuth unconfigured/mismatched | `backend/.env` keys; `auth_routes.py:36`; `Login.jsx:38-39` | Login non-functional out of the box |
| B-08 | `/chat-assistant` calls `get_user_profile()` without a user | `main.py:541`; `Depends` object has no `.get` (**V-Run**) | 500 on every chat request |
| B-09 | `suggested_slots` column missing | §5.4 | `POST /drafts` fails |
| B-10 | Migration not applied/committed; app assumes it | `git status`; `main.py:212,290,496` | Inserts/queries fail on a fresh DB |

### 6.2 Security / tenancy

- Public ingress: `POST /process-email` unauthenticated, always uses `slug='default'` (`main.py:94-106,157-160`). Anyone who can reach port 8000 can inject emails that are classified and dispatched.
- Cross-tenant reads: `monitor.py:71-94` and `main.py:377-396` do not filter by `organization_id`; `GET /scheduled-emails` and the monitor expose all orgs.
- Unauthenticated writes: `PUT/DELETE /drafts/{id}`, `POST /execute-draft/{id}`, `PUT /email-actions/{id}/scheduling`, `PATCH .../set-time`, `PATCH .../confirm`, `PUT .../ignore`, `POST /chat-assistant` (`main.py:318-476,531`).
- Default JWT secret (`auth.py:26`), ephemeral Fernet key (`credential_broker.py:36-41`), tokens in `localStorage` (`AuthContext.jsx:49-50`), no OAuth `state` (`Login.jsx:42-48`).
- Request logger writes full URLs (including `?token=` if used) to a git-tracked file (`main.py:27-32`; `git ls-files` shows `backend/requests.log`).
- No rate limiting, no input sanitization, no prompt-injection defenses, no RLS.
- n8n credentials are embedded in exported JSON (IDs, Twilio numbers, Slack channel) — importing these files elsewhere leaks/binds them (`Post Urgent_Fire_v2.json`).

### 6.3 Correctness / data integrity

- `seed_dashboard.py` deletes **all** `email_actions` then inserts fake data (`:47-69`) — destructive if run against a real DB.
- `main.py:194` passes `default_org_id` (possibly `None`) to the background dispatcher; `None` never matches a UUID.
- `main.py:175-178` swallows insert errors and still returns `{"status":"success"}` with `email_action_id: null`.
- `execute-draft` marks `Executed` even if n8n fails (`main.py:362-369`).
- `Draft Execution` “Mark Action Executed” uses the draft id (`Draft Execution.json`), likely updating the wrong email action.
- `dispatcher._extract_parameters` sends `None` start/end times (`:267-268`).
- Classifier urgency normalization inflates legitimate 0–10 scores (10→100, 3→30) and does not floor negatives (`classifier_agent.py:131-136`).
- Idempotency key includes a fresh random `request_id`, so it never dedupes (`dispatcher.py:60,283-295`).
- `Vision` switch hardcodes `priority@example.com` / `blacklist@example.com`.
- `Vision` replaces `content` with the Gemini analysis when an attachment exists (HTTP node expression), so the classifier sees the analysis as the email body.
- `Chat` fetches the last 10 emails without org scope (`main.py:548`).
- `monitor` `ORDER BY id DESC` rather than timestamp (`monitor.py:90`).
- Redis lock is never released (`main.py:402-406`).

### 6.4 Architecture / maintainability

- Two orchestrators: Python builds `command_package`, n8n independently performs business logic (slot hunting, tiering, status switches, draft generation) — the “split-brain” the Spec 01 docset was meant to remove (`new docs/maileo_spec_01_foundation_architecture (3).md`).
- Two schema sources (`init_db.py`, migration 001) with no migration runner/version table; `seed_rag.py` drops a table migration alters.
- Import-time side effects: `auth.py` creates a table; `researcher_agent.py` loads a model; `database.py` creates an engine (unused).
- Pervasive copy-paste `psycopg2.connect` blocks (no connection pool).
- Dead code: `database.py`, `CommandCenter.jsx`, `Dashboard.jsx`, `VisionArchive.jsx`, `Copy of workflows/*`, root cleanup/fix/generate scripts.
- No typed API client; frontend hardcodes URLs and assumes response shapes.
- Logs committed to git; `requests.log` grows unbounded.
- Unpinned dependencies; `package.json` ranges vs. lockfile drift risk.

### 6.5 Leftover hackathon/demo hardcoding

| Item | Evidence |
|---|---|
| Mock graph IDs injected into every payload | `planner_agent.py:60-84,121-148,180-191` |
| Single-row corporate registry | `backend/data/user_registry.csv` (one user, `exampletcj@gmail.com`) |
| Hardcoded receiver | `main.py:85` (`user@corporate.com`) |
| 4 hardcoded RAG policies | `seed_rag.py:13-18` |
| 50 random dashboard rows with celebrity senders | `seed_dashboard.py:8-13,50-69` |
| Mock profile / “Saved” on failure | `PersonalSpace.jsx:11-16,46-50` |
| Hardcoded analytics trends | `Analytics.jsx:180-208` |
| Hardcoded n8n credential IDs / Twilio / Slack / Jira | workflow JSON |
| `sent_history.json` (2 B), `simulation_db.json` (14 B) | root files |

---

## 7. Git / Version History Signal

- **Repository:** `origin https://github.com/Tanishq-j/AI-email.git`; branch `main` only; no other local/remote branches, no stashes (`git branch -a`, `git stash list`).
- **Commit count:** 52; first commit `4026a38` on 2026-04-08.
- **Last meaningful commits:**

| Commit | Date | Subject |
|---|---|---|
| `01d6840` | 2026-05-28 | chore: add initial request logs for API monitoring and tracking |
| `8b4f172` | 2026-05-28 | chore: add backend request logs and n8n automation workflow files |
| `27fae03` | 2026-05-28 | feat: add master meeting controller and supporting automation workflows |
| `6ae1d26` | 2026-05-28 | docs: add technical documentation and capture initial request logs |
| `43fca55` | 2026-04-18 | feat: implement planner agent with Groq integration and rule-based fallback |

- **Last activity:** 2026-05-28; audit date is 2026-11-03 → ~5 months idle.
- **Working tree (V-Run):** 38 entries — 17 modified, 21 untracked.
  - Modified: `backend/app/dispatcher.py`, `backend/app/main.py`, `backend/requirements.txt`, `frontend/package-lock.json`, `frontend/src/App.jsx`, plus logs/pycache.
  - Untracked: `backend/app/auth.py`, `auth_routes.py`, `contract.py`, `credential_broker.py`, `idempotency.py`, `backend/migrations/`, `frontend/src/components/Login.jsx`, `ProtectedRoute.jsx`, `frontend/src/contexts/`, `frontend/.env.example`, `backend/package-lock.json`, plus `new docs/*` and `MAILEO_FULL_AUDIT_REPORT.md`.
  - **The entire Spec-01 auth/tenancy/contract layer is uncommitted.**
- **Tracked logs:** `backend/boot.log`, `backend/debug.log`, `backend/debug_error.log`, `backend/requests.log` (`git ls-files`). No root `.gitignore`; `backend/.gitignore` ignores `.env`, `venv`, `data`; `frontend/.gitignore` ignores `.env`, `node_modules`, `dist`.
- **Abandoned work:** no branches, but unmerged local work is effectively the uncommitted auth/migration layer. The previous audit report and specs are also untracked.

---

## 8. Honest Summary

If someone ran this repository end-to-end today, the most likely outcome is: the backend fails to import because PyJWT is missing from the prepared virtualenv; even after installing it, the dashboard requires Google login that has no client ID/secret and a redirect URI that does not match the backend; the ingress `POST /process-email` is unauthenticated and several read/write endpoints are also unprotected, but the dashboard itself is gated by the broken login. The genuinely working pieces are narrow: n8n can poll Gmail, optionally run Gemini on an attachment, POST text to FastAPI; the four-node LangGraph pipeline can classify and summarize an email with Groq; pgvector can retrieve four hardcoded policy snippets; the React build renders a real feed/draft/monitor UI against those endpoints. The “autonomy” stops there: the dispatcher cannot obtain a credential, its failure path raises a Pydantic error, and the n8n workflows expect a completely different JSON shape than the contract envelope, so urgent escalation and calendar booking do not complete. Draft sending and profile/chat paths have independent defects (missing column, missing auth/recipient, broken dependency call, false success reporting).

The single biggest gap between the documented vision and the working code is **the integration contract and credential layer**: the project is documented as a multi-tenant “autonomous OS” that safely executes Gmail/Calendar/Slack/Jira/Notion/Outlook/Teams actions, but in code there is no working per-tenant credential provisioning, no workflow that consumes the new contract, and no end-to-end action that has been shown to succeed without hand-editing database rows and workflow JSON. Multi-tenancy is half-scaffolded (schema + some read scoping), and the newest auth/tenancy/contract code is not even committed. Until that layer is made real and tested against a live n8n instance, the defensible description is: a single-tenant demo of Gmail ingestion + LLM triage + policy RAG + a dashboard, with cross-platform automation existing as workflow files and intent, not as a functioning path.

---

## Appendix A — Commands run and results (supporting evidence)

| Command | Result |
|---|---|
| `python -m compileall -q backend\app` | Exit 0 (syntax only). |
| `python -c "import app.main"` | `ModuleNotFoundError: No module named 'jwt'`. |
| `python -c "importlib.util.find_spec('jwt')"` | `False`. |
| `pip show PyJWT` | No output (not installed). |
| `pip list` (backend venv) | fastapi 0.135.3, langgraph 1.1.6, langchain 1.2.15, langchain-groq 1.1.2, sentence-transformers 5.4.1, torch 2.11.0, psycopg2-binary 2.9.11, redis 7.4.0, pandas 3.0.2, SQLAlchemy 2.0.49, cryptography 46.0.7, uvicorn 0.44.0, python-dotenv 1.2.2. |
| `python -c "ContractResponse(..., error={'code':..., 'message':'m', 'platform_raw_error': None})"` | `ValidationError: error.platform_raw_error Input should be a valid string`. |
| `python -c "from fastapi import Depends; hasattr(Depends(lambda: None),'get')"` | `False` (confirms `/chat-assistant` failure mode). |
| `npm run build` (`frontend/`) | Success: Vite 8.0.7, 2,754 modules, `dist/assets/index-*.js` 890.18 kB; only chunk-size warning. |
| `docker ps` / `docker --version` | Docker CLI not recognized → live services unverified. |
| `git status --porcelain` | 38 entries (17 modified, 21 untracked). |
| `git log --oneline -20` | Last commit 2026-05-28. |

## Appendix B — Cross-check against the prior audit

| Prior report claim (`new docs/MAILEO_FULL_AUDIT_REPORT.md`) | This audit |
|---|---|
| LangGraph used; 4 nodes; Redis only a lock; RAG real; no OpenClaw | **Agrees** (line numbers differ; `main.py` lock moved to `401-406`). |
| Backend dependencies unpinned; sentence-transformers missing from requirements | **Agrees**, and adds that PyJWT is declared but not installed in the prepared venv, which the prior report did not flag. |
| n8n workflows contain business logic and expect legacy payloads | **Agrees**, and adds the concrete `ContractResponse` validation crash and the `Save Draft` missing-`recipient` 422/403. |
| Auth/multi-tenancy is partial | **Agrees**, and adds the `Depends(verify_token)` query-param bug and the OAuth redirect/client-ID mismatch. |
| `suggested_slots`/schema issues | Prior report mentions schema fragility; this audit verifies the column is referenced but never created. |
| “Production-ready” claims in README/readiness report | **Contradicted** by current runtime: import failure, unconfigured OAuth, failed dispatch. |

## Appendix C — Scope limits

- No live Postgres/Redis/n8n/Google/Groq calls were made. Claims about applied migrations, container state, credential validity, and LLM output quality are explicitly marked **U-Live**.
- No code was changed. `frontend/dist` was regenerated by the build command (generated artifact only).
- Line numbers refer to the workspace state at audit time; uncommitted files may change.
