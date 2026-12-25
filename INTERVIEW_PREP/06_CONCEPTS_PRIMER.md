# 06 — Concepts Primer (Basics → Practitioner → Expert)

> **30-Second Summary:** Plain-English explanations, analogies, and 3-level breakdowns (*Beginner → Practitioner → Expert*) for every core concept in Maileo, ordered from foundational to advanced.

---

## 1. REST API & FastAPI (`main.py`)
- **What it is:** A web server framework in Python that maps HTTP URLs (`GET /drafts`, `POST /execute-draft/{id}`) to Python functions and validates inputs/outputs with Pydantic.
- **Analogy:** A restaurant waiter taking your order on a structured slip (Pydantic), checking your VIP card (`Depends(get_current_user)`), and passing the ticket to the kitchen (Celery/Postgres).
- **Beginner:** FastAPI turns Python functions into fast, auto-documented HTTP endpoints (`/docs`).
- **Practitioner:** Uses `Depends(...)` for dependency injection (auth, DB connections), `lifespan` for startup/shutdown, and returns `HTTP 202 Accepted` for async background jobs.
- **Expert:** Runs on ASGI (`Uvicorn`); sync endpoints run in AnyIO's threadpool while `async def` endpoints share the event loop—blocking I/O inside `async def` stalls the loop.

## 2. Pydantic Validation (`ai/schemas.py`, `dispatch/models.py`)
- **What it is:** A Python library that checks data types and constraints at runtime using type hints.
- **Analogy:** A bouncer at a door checking that every JSON field matches the exact dress code (`category` in allowed enum, `urgency_score` 0–100) before letting it into your app.
- **Beginner:** Converts raw JSON from users or LLMs into validated Python objects or raises a clear error.
- **Practitioner:** Used for API bodies, `ClassificationOutput` / `PlannerOutput` LLM schemas, and `ExecutorRequest` / `HttpInstruction` contracts.
- **Expert:** In Pydantic v2, `BaseModel` defaults to `extra='ignore'`, which silently drops undeclared fields—a real bug we caught when `ExecutorRequest` dropped `demo_session_id` until we declared it explicitly.

## 3. JWT & Refresh Tokens (`auth.py`, `auth_routes.py`)
- **What it is:** A **JWT** (JSON Web Token) is a digitally signed (`HS256`) JSON payload proving who you are (`user_id`, `organization_id`, `exp`). A **refresh token** is a longer-lived secret stored hashed in Postgres to mint new short-lived JWTs.
- **Analogy:** A JWT is a stamped wristband valid for 1 hour; a refresh token is your ID at the front desk to get a new wristband without re-logging in with Google.
- **Beginner:** Sent in `Authorization: Bearer <token>` so the server knows who is calling without querying Google on every click.
- **Practitioner:** Maileo rejects `alg:none`, expired, wrong-key, and tampered JWTs, and checks `users.status != 'suspended'` in Postgres on `/auth/refresh` (immediate suspension revocation).
- **Expert:** Stateless JWTs cannot be revoked instantly before `exp`; pairing short-lived JWTs with DB-backed SHA-256 `refresh_tokens` balances low DB load with revocability.

## 4. PostgreSQL Row-Level Security (RLS) (`database.py`, `007_*.sql`)
- **What it is:** A database-level firewall rule (`CREATE POLICY ... USING (organization_id = current_setting('app.current_org_id', true)::uuid)`) that hides rows belonging to other organizations.
- **Analogy:** Magic glasses in a shared library: Tenant A puts on Tenant A's glasses and literally cannot see Tenant B's books on the same shelf.
- **Beginner:** Ensures Organization A can never read or edit Organization B's emails, even if application code forgets a `WHERE organization_id = ...` filter.
- **Practitioner:** Enabled with `FORCE ROW LEVEL SECURITY` on tenant tables and enforced via the non-superuser `maileo_app` role (`NOBYPASSRLS`). Background workers use `maileo_system` (`BYPASSRLS`).
- **Expert:** `set_config('app.current_org_id', org_id, true)` scopes the setting to the current transaction (`is_local=true`), preventing connection-pool bleed across requests.

## 5. Encryption at Rest vs. Hashing (`broker/encryption.py`, `notifications/service.py`)
- **What it is:** **Encryption** (Fernet: AES-128-CBC + HMAC-SHA256) scrambles data so only someone with `TOKEN_ENCRYPTION_KEYS` can decrypt it back. **Hashing** (SHA-256 / HMAC-SHA256) is one-way, used for lookup/deduplication (`value_hash`, `content_hash`, `refresh_tokens`).
- **Analogy:** Encryption is a locked safe (you can unlock it to read the letter); hashing is a fingerprint (you can verify a match, but can't reconstruct the person).
- **Beginner:** OAuth tokens and email/document chunks (`content_enc`) are encrypted; refresh tokens and phone lookup hashes are hashed.
- **Practitioner:** Supports `MultiFernet` key rotation (`python -m app.cli crypto rotate`).
- **Expert:** Vector embeddings (`vector(384)`) cannot be encrypted if pgvector needs to compute cosine distance (`<=>`), so raw text is encrypted in `content_enc` while embeddings are protected by RLS.

## 6. Chunking & Embeddings (`context/chunking.py`, `context/embedder.py`)
- **What it is:** **Chunking** splits long emails/docs into ~`3200`-char (~800-token) pieces with `400`-char overlap. **Embeddings** convert each piece into a 384-number vector (`BAAI/bge-small-en-v1.5`) representing its semantic meaning.
- **Analogy:** Instead of searching a whole 50-page book at once, you index each paragraph on an index card with a few overlapping sentences at the top/bottom so context isn't cut in half.
- **Beginner:** Enables searching by *meaning* ("server outage") even if the email says ("pods crash-looping").
- **Practitioner:** Uses local ONNX FastEmbed (~158 MB RSS) baked into `worker` (`OFFLINE_OK`) rather than 474 MB PyTorch or paid OpenAI APIs.
- **Expert:** Overlap prevents losing cross-boundary facts; `clean_for_index` strips email signatures/reply chains first so boilerplate doesn't pollute vector similarity.

## 7. Vector Database & RAG Ranking (`pgvector`, `context/retrieval.py`)
- **What it is:** **RAG** (Retrieval-Augmented Generation) finds relevant past context from `pgvector` and injects it into the LLM prompt so the LLM answers using real company facts instead of guessing.
- **Analogy:** Open-book exam: before answering, the AI checks the 6 most relevant, recent, and Jira-linked notes from your company binder.
- **Beginner:** Uses `<=>` cosine distance in PostgreSQL to find top candidates.
- **Practitioner:** Combines cosine similarity (`0.7` weight) + exponential recency decay (`0.3 * exp(-0.05 * age_days)`) + `+0.35` Jira-key link boost + source diversity cap (`3` per `source_type`).
- **Expert:** Filters by `organization_id`, `visibility` (`org` vs `private_user`), and `expires_at` inside SQL before ranking, guaranteeing zero cross-tenant leakage.

## 8. LangGraph & Multi-Provider LLM Gateway (`graph.py`, `ai/gateway.py`)
- **What it is:** **LangGraph** models AI workflows as a state machine (nodes + conditional edges). **LLMGateway** routes LLM requests across Groq → Gemini → OpenRouter with Redis rate-limit/cooldown tracking.
- **Analogy:** LangGraph is an assembly line with a smart fork (skip the research station if the mail is just junk/FYI); LLMGateway is a backup generator that switches power grids in milliseconds if Groq is overloaded.
- **Beginner:** `GraphState` flows through `identity` → `classifier` → (optional `researcher`) → `planner`.
- **Practitioner:** Wraps untrusted text in `<<<UNTRUSTED_CONTENT>>>` delimiters and enforces `degraded=True` safety downgrade if LLMs fail.
- **Expert:** `LLMGateway` uses `max_context_tokens * 3` pre-trimming and Gemini's `8.0s` strict timeout to avoid worker stalls.

## 9. Message Queues, Celery, Redis Locks & Idempotency (`queue/`, `broker/`)
- **What it is:** A **queue** decouples receiving work from executing it slowly. **Idempotency** means running the same operation twice has the exact same effect as running it once.
- **Analogy:** Taking a numbered ticket at a bakery (Redis holds the ticket number, not the cake). Even if you accidentally press the ticket button twice (`idempotency_key`), you only get one cake.
- **Beginner:** Celery workers pull IDs from 5 priority queues (`critical > actions > pipeline > ingest > maintenance`).
- **Practitioner:** Distributed Redis locks (`connection_lock`) serialize OAuth refreshes; `FOR UPDATE SKIP LOCKED` prevents overlapping Beat polls.
- **Expert:** Outbound sends use **at-most-once** semantics (`pending -> dispatched` before HTTP, never auto-retried on crash, recovered via `sweep_stuck_work` -> `outcome_unknown`), whereas inbound ingestion uses **idempotent at-least-once** (`ON CONFLICT DO NOTHING`).
