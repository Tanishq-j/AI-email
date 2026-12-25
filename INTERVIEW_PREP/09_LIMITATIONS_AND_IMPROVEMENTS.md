# 09 — Limitations, Technical Debt, and Improvements

> **30-Second Summary:** 10 honest limitations discovered in the repo and our audit, how an interviewer might probe each one, and crisp "If I had one more week" and "100x scale" answers.

---

## 1. Ten Honest Limitations

| # | Limitation | Why It Matters | Concrete Improvement |
| :--- | :--- | :--- | :--- |
| **1** | **No BM25 / lexical search in RAG** | Exact product codes or names not in Jira keys may rank lower on pure cosine similarity. | Add PostgreSQL `tsvector` + GIN index and Reciprocal Rank Fusion (RRF). |
| **2** | **15-query `context eval` set** | Each query is ~6.7% of the score; doesn't cover Slack/Jira multi-source queries. | Expand `tests/context_eval/fixtures.jsonl` to 50–100+ labeled queries. |
| **3** | **No OCR for scanned image PDFs** | `pypdf` extracts embedded PDF text only; scanned PDFs yield empty text. | Add Tesseract/Azure Document Intelligence fallback when `pypdf` text is empty. |
| **4** | **Unpinned `requirements.txt` (`ISS-006`)** | All 22 Python packages lack `==` pins, risking non-reproducible builds. | Pin exact tested versions via `pip freeze`. |
| **5** | **Dev `db` image is PG 15.4 vs Neon PG 18.7 (`ISS-002`)** | Violates dev/prod parity (`pg_dump` mismatch). | Upgrade `docker-compose.yml` `db` to `pgvector/pgvector:pg18`. |
| **6** | **From-scratch migration gaps (`ISS-003/004/015`)** | `init_db.py` misses `knowledge_base`; `002_provisioned_workflows.sql` isn't idempotent; `012` lacks `demo_sessions` RLS/grants. | Fix `init_db.py`, add idempotency guards, and include `demo_sessions` RLS in migration `013`. |
| **7** | **Slack webhook skips sig check if secret unset (`ISS-011`)** | Misconfigured prod env could accept unsigned webhooks. | Fail closed (`503`) in production when `SLACK_SIGNING_SECRET` is empty. |
| **8** | **Historical secret in git (`ISS-005`)** | Old commit `b77df04f` contains a Groq key (`gsk_...`) in `backend/.env`. | Rotate key in Groq Console and rewrite history before public release. |
| **9** | **No OpenTelemetry distributed tracing** | API → Redis → Celery → LLM traces are correlated manually via logs/request IDs. | Add OpenTelemetry SDK exporting spans to Application Insights / Jaeger. |
| **10** | **Telegram & Twilio live channels unverified** | Code & unit tests pass, but live `.env` credentials are not yet configured. | Provision bot token & Twilio SID/auth token and run live Phase 7.3–7.4 tests. |

---

## 2. "If I Had One More Week"
1. Add PostgreSQL `tsvector` + RRF hybrid search and expand `context eval` to 100 labeled queries + a 250-email classification accuracy harness.
2. Add OpenTelemetry tracing across FastAPI → Celery → `LLMGateway` → `DirectExecutor`.
3. Close the remaining migration idempotency (`ISS-003/004/015`), pin `requirements.txt`, and add IP rate limiting on `POST /demo/session`.

## 3. "If This Had 100x Users / Data"
1. **Compute:** Scale stateless FastAPI behind a load balancer and run multiple Celery worker replicas split by queue (`actions`/`critical` dedicated vs `pipeline`).
2. **Vector DB:** Tune `pgvector` `HNSW` indexes (or move to Azure AI Search) as `context_chunks` scales past millions of rows, with connection pooling (`PgBouncer` / Neon pooler).
3. **Redis:** Move from single-node AOF Redis (`150 MB`) to a managed HA Redis cluster with separate broker and cache/quota instances.
