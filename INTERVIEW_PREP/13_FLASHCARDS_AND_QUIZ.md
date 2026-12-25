# 13 — Flashcards, Multiple-Choice Quiz, and Spot-the-Bug

> **30-Second Summary:** Rapid-fire revision before your interview: 40 flashcards for instant recall, 15 MCQs with explanations, and 5 real "spot the bug / explain this snippet" exercises from the Maileo codebase.

---

## 1. 40 Flashcards (Q → A)

1. **Embedding model?** → `BAAI/bge-small-en-v1.5` (384 dimensions, MIT License) via FastEmbed ONNX.
2. **Why FastEmbed over PyTorch?** → ~158 MB RSS vs ~474 MB PyTorch; fits 1 GB `e2-micro` VM.
3. **Which Docker image bakes the embedder?** → `worker` (`BAKE_EMBEDDER=true`); `backend` skips it (`893 MB` vs `1.02 GB`).
4. **Vector DB & version?** → Neon Serverless PostgreSQL 18.7 with `pgvector 0.8.7`.
5. **Vector similarity operator in pgvector?** → `<=>` (cosine distance; similarity = `1 - distance`).
6. **Chunk target & overlap sizes?** → `3200` chars (~800 tokens) target, `400` chars (~100 tokens) overlap (`chunking.py`).
7. **Gmail indexing max chars?** → `GMAIL_CONTEXT_MAX_CHARS = 3000` (`clean_for_index`).
8. **RAG ranking formula?** → `0.7 * sim + 0.3 * exp(-0.05 * age_days) + 0.35 (if Jira-key match)`.
9. **RAG diversity cap?** → Max `3` chunks per `source_type` (unless Jira-linked).
10. **Slack context mode?** → `transient` (300s in-memory cache only, never stored in Postgres).
11. **Jira & Gmail context modes?** → `stored` org-wide (Jira) and `stored` `private_user` (Gmail), Fernet-encrypted.
12. **LangGraph 4 nodes?** → `identity_node`, `classification_node`, `researcher_node`, `planner_node`.
13. **When is `researcher_node` skipped?** → `FYI_Read` and `Cold_Outreach` (`should_research` in `graph.py`).
14. **LLMGateway priority order?** → `Groq (qwen/qwen3.8-27b)` → `Gemini (gemini-flash-latest, 8.0s)` → `OpenRouter (openrouter/free)`.
15. **Why was Mistral removed?** → Hit `HTTP 402` (billing required).
16. **Degraded safety policy?** → If `degraded=True`, `planner_agent` forces `send_email`/`create_event` to `archive_or_notify` + `pending`.
17. **Prompt injection delimiters?** → `<<<UNTRUSTED_CONTENT>>>` and `<<<UNTRUSTED_RETRIEVED_CONTEXT>>>`.
18. **Celery queue priority order?** → `critical > actions > pipeline > ingest > maintenance`.
19. **Worker memory & concurrency flags?** → `--concurrency=1 --prefetch-multiplier=1 --max-memory-per-child=380000`.
20. **What do Redis & Celery payloads carry?** → Identifiers only (`connection_id`, `gmail_message_id`, `action_request_id`), zero email bodies.
21. **Beat polling lock mechanism?** → PostgreSQL `FOR UPDATE SKIP LOCKED` + Redis `connection_lock`.
22. **Initial Gmail backfill limit?** → `GMAIL_INITIAL_BACKFILL_MAX = 100` recent `INBOX` messages (`gmail_poller.py`).
23. **Per-org pipeline fairness cap?** → `ORG_MAX_INFLIGHT_PIPELINE = 2` (`FAIRNESS_SLOT_TTL = 300s`).
24. **Outbound HTTP executor?** → `DirectExecutor` (`httpx`), replacing n8n runtime (saving ~250–550 MB RAM).
25. **Wave-1 6 actions?** → Gmail `send_email`, Calendar `freebusy_query` & `create_event`, Slack `post_message`, Jira `create_issue` & `add_comment`.
26. **At-most-once state transition?** → `pending` → `dispatched` *before* HTTP call; never auto-retried on worker crash.
27. **Stuck dispatch sweeper threshold?** → `STUCK_DISPATCH_MINUTES = 10` → `outcome_unknown` / `send_unknown`.
28. **Approval endpoint status code?** → `POST /execute-draft/{draft_id}` returns `HTTP 202 Accepted`.
29. **DB role for tenant API requests?** → `maileo_app` (`NOSUPERUSER NOBYPASSRLS`) with `FORCE ROW LEVEL SECURITY`.
30. **DB role for background workers?** → `maileo_system` (`NOSUPERUSER BYPASSRLS`).
31. **Encryption algorithm?** → Fernet (`MultiFernet`, AES-128-CBC + HMAC-SHA256) via `TOKEN_ENCRYPTION_KEYS`.
32. **Audit log protection?** → `BEFORE UPDATE OR DELETE` trigger (`prevent_audit_log_modification`).
33. **Notification escalation ladder (critical)?** → `webpush`/`telegram` (0s) → `twilio_sms` (120s) → `twilio_voice` (300s).
34. **Alert deduplication & storm threshold?** → 30-min `dedupe_key` bucket; `is_digest = True` if `>= 10` alerts/hour.
35. **Redis outage behavior?** → Fail closed on locks, OAuth state, rate limits; fail open on Calendar cache.
36. **`context eval` Recall@5 & leaks?** → `93.3%` (`14/15` queries), `0` privacy leaks, `p50=35.8ms`, `p95=57.3ms`.
37. **20k-chunk RLS query latency?** → `22.962 ms` (`EXPLAIN ANALYZE` with `idx_ctx_chunks_filter`).
38. **VM target & measured RSS?** → GCP `e2-micro` (1 GB RAM); `523.9 MiB` idle / `594.8 MiB` peak.
39. **Demo outbound protection?** → `demo_outbound_allowlist` checked in `DirectExecutor` *before* token lookup or HTTP.
40. **Full pytest result?** → `131 passed, 3 skipped` (`18/18` RLS tests on Neon).

---

## 2. 15 Multiple-Choice Questions (MCQs)

1. **What happens if `worker-1` is `SIGKILL`ed mid-`send_email`?**
   - A) Celery retries immediately  B) Row stays `dispatched`, no retry, sweeper marks `outcome_unknown` after 10m  C) Draft is deleted  D) Redis replays it
   - **Answer: B** — At-most-once safety prevents duplicate sends.
2. **Which LangGraph categories skip `researcher_node`?**
   - A) `Urgent_Fire` & `Scheduling`  B) `FYI_Read` & `Cold_Outreach`  C) `Action_Required`  D) None
   - **Answer: B** — `should_research` skips RAG for `FYI_Read` and `Cold_Outreach`.
3. **Why does `get_valid_access_token` use `connection_lock`?**
   - A) Encrypt tokens  B) Prevent concurrent refresh race on rotating tokens (Atlassian)  C) Rate-limit users  D) Bypass RLS
   - **Answer: B** — Single-flight refresh avoids invalidating rotating refresh tokens.
4. **How is `content_enc` stored vs `embedding` in `context_chunks`?**
   - A) Both plaintext  B) Both Fernet-encrypted  C) Text is Fernet-encrypted, vector is plaintext protected by RLS  D) Stored in Redis
   - **Answer: C** — `pgvector` needs numeric vectors for `<=>` cosine distance.
5. **What does `maileo_app` have on `signup_requests` and `refresh_tokens`?**
   - A) `SELECT`  B) `ALL`  C) Zero privileges (`permission denied`)  D) `INSERT` only
   - **Answer: C** — System-only tables are isolated to `maileo_system`.
6. **What happens on `LLMGateway` if Groq hits HTTP 429?**
   - A) Fails immediately  B) Sets Redis `cooldown_until`, logs `'fallback'`, tries Gemini (`8.0s` timeout)  C) Retries Groq 10 times  D) Disables Redis
   - **Answer: B**.
7. **Which component bakes `BAAI/bge-small-en-v1.5` into its Docker image?**
   - A) `backend`  B) `worker`  C) `caddy`  D) `redis`
   - **Answer: B** (`BAKE_EMBEDDER=true`).
8. **What is the chunk size and overlap in `chunking.py`?**
   - A) `500` / `50`  B) `1000` / `200`  C) `3200` / `400`  D) `8192` / `0`
   - **Answer: C** (`TARGET_CHUNK_CHARS=3200`, `OVERLAP_CHARS=400`).
9. **How does `tick_gmail_polls` prevent duplicate polling across Beat ticks?**
   - A) Python `threading.Lock`  B) Postgres `FOR UPDATE SKIP LOCKED`  C) `time.sleep`  D) Memcached
   - **Answer: B**.
10. **What happens when Redis is unreachable during `save_oauth_state`?**
    - A) Falls back to local dict  B) Fails closed (`RuntimeError`)  C) Skips state check  D) Uses Postgres
    - **Answer: B** — Security-critical Redis dependencies fail closed.
11. **What does `DemoSandbox` use to isolate concurrent visitors?**
    - A) Single global lock  B) `demo_sessions` (`session_token`)  C) IP-only cookies  D) Separate VMs
    - **Answer: B**.
12. **Which RAG retrieval feature is NOT implemented in the current repo?**
    - A) `pgvector` cosine distance  B) Exponential recency decay  C) Jira-key link boost  D) BM25 lexical search
    - **Answer: D** — Only vector + recency + Jira-key boost exist today.
13. **What is the Celery countdown cap in `notifications/service.py` and retries?**
    - A) `60s`  B) `300s`  C) `900s` (15 min)  D) `7200s`
    - **Answer: C** — Kept well below the `7200s` Redis visibility timeout.
14. **How are Slack workspace messages handled in Context Store?**
    - A) Stored encrypted forever  B) `transient` (300s in-memory cache only)  C) Stored plaintext  D) Sent to S3
    - **Answer: B** (per `STOP D`).
15. **What is `POST /execute-draft/{draft_id}`'s HTTP status when queued?**
    - A) `200 OK`  B) `201 Created`  C) `202 Accepted`  D) `204 No Content`
    - **Answer: C**.

---

## 3. 5 "Spot the Bug / Explain This Snippet" Exercises (Real Bugs Caught in Audit)

1. **Snippet A (`backend/app/dispatch/models.py` + `executor.py`):**
   - `ExecutorRequest` omitted `demo_session_id: Optional[str] = None`, and `executor.py` checked `json_payload.get("to")` on a Gmail payload that only had `{"raw": base64_email}`.
   - *Bug:* Pydantic silently ignored `demo_session_id`, and `to` was `None`, bypassing the demo allowlist! *Fix:* Declare `demo_session_id` on `ExecutorRequest` and decode base64url MIME `To`/`Cc`/`Bcc` headers.
2. **Snippet B (`backend/app/ai/gateway.py`):**
   - `_log_call(..., "rate_limited", ...)` inside `try ... except Exception: self.db_conn.rollback()`.
   - *Bug:* `llm_usage_outcome_check` only permits `('ok', 'error', 'fallback', 'skipped')`, so `'rate_limited'` failed silently (`CI-3`). *Fix:* Use `'fallback'` and `logger.warning(...)`.
3. **Snippet C (`backend/app/routers/monitor.py`):**
   - `@router.get("/escalations") def get_escalations(limit: int = 15):` connected with owner `DATABASE_URL` and had no `Depends(get_current_user)`.
   - *Bug:* Unauthenticated cross-tenant data leak (`ISS-017`). *Fix:* Add `Depends(get_current_user)` + `get_db_connection(org_id)` RLS.
4. **Snippet D (`backend/app/ingestion/service.py`):**
   - Inserted raw `Date` header `"Wed, 09 Dec 2026 07:43:19 -0800 (PST)"` into PostgreSQL `TIMESTAMP`.
   - *Bug:* Postgres rejects `(PST)` timezone suffix. *Fix:* Parse with `email.utils.parsedate_to_datetime`.
5. **Snippet E (`frontend/src/contexts/AuthContext.jsx`):**
   - Set `axios.defaults.headers.common['Authorization']` inside `useEffect([accessToken])` after children mounted.
   - *Bug:* On browser refresh, child API calls fired before the header was set → `401` → logged user out. *Fix:* Initialize synchronously from `localStorage` + axios request interceptor.
