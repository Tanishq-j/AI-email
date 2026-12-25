# Context Spikes (S2, S3, S4) Findings & Measurements

**Date:** November 20, 2026  
**Purpose:** Technical measurements and verification for Spec 04 §5.

---

## 1. Spike S2 — Slack Behavior & Events Protocol

### Measurements & Official Protocol Requirements
1. **Request Signature Verification:**
   - Header: `X-Slack-Signature` (format: `v0=hash`), `X-Slack-Request-Timestamp`.
   - Signature base string: `v0:{timestamp}:{raw_body_bytes}`.
   - Algorithm: HMAC-SHA256 with `SLACK_SIGNING_SECRET`.
   - Security checks:
     - Constant-time comparison (`hmac.compare_digest`).
     - Replay prevention: reject timestamps older than 300 seconds (`abs(time.time() - ts) > 300`).
2. **`url_verification` Challenge:**
   - Webhook receiver must respond to `{"type": "url_verification", "challenge": "..."}` with `{"challenge": "..."}` and `Content-Type: text/plain` (or JSON).
3. **Acknowledgment Window:**
   - Slack requires HTTP 200 within **3 seconds** of delivery. Slow processing triggers automatic retries (up to 3 times, indicated by `X-Slack-Retry-Num`).
   - Implementation: receiver persists encrypted raw payload to `context_inbox` and acknowledges HTTP 200 immediately, deferring processing to Celery worker queue `ingest`.
4. **Mandatory Lifecycle Events:**
   - `app_uninstalled`: Triggers immediate revocation of platform connection and hard deletion of all associated Slack context.
   - `tokens_revoked`: Triggers token revocation and context invalidation.
5. **Rate Limits on Unlisted Apps:**
   - `conversations.history` is throttled to 1 request/min with max 15 messages.
   - In `transient` mode, the worker limits channel history fetches to at most 2 opted-in channels per run with a 5-minute in-process memory cache to respect the throttling ceiling.

---

## 2. Spike S3 — Jira Webhooks & Atlassian API

### Measurements & Protocol Details
1. **Dynamic Webhook Registration:**
   - Endpoint: `POST /rest/api/3/webhook` (requires `manage:jira-webhook` scope).
   - Payload:
     ```json
     {
       "url": "https://maileo.internal/api/v1/webhooks/jira/<token>",
       "webhooks": [
         {
           "events": ["jira:issue_created", "jira:issue_updated", "jira:issue_deleted", "comment_created", "comment_updated", "comment_deleted"],
           "jqlFilter": "project in (ABC, XYZ)"
         }
       ]
     }
     ```
2. **Authenticity & Security:**
   - Atlassian Cloud dynamic webhooks do not support custom HMAC signing secrets per webhook.
   - Security Architecture: Maileo generates a cryptographically random 32-byte URL token (`secrets.token_urlsafe(32)`).
   - Only the **SHA-256 hash** of the token is stored in `webhook_endpoints.token_hash`.
   - The token in the URL path is verified via constant-time hash comparison upon delivery.
   - Request body size cap: 1 MB.
3. **Webhook Lifecycle & Expiry:**
   - Dynamic webhooks expire after **30 days**.
   - Renewal: Daily Celery beat task `jira_refresh_webhooks` calls `PUT /rest/api/3/webhook/refresh` for any webhook expiring within 10 days.

---

## 3. Spike S4 — Embedding & Vector Search Measurement

### Empirical Hardware Benchmark
Measured directly on the development environment (Python 3.11, Windows):

| Parameter | Measurement | Notes |
|:---|:---|:---|
| **Model** | `all-MiniLM-L6-v2` (`sentence-transformers`) | 6-layer MiniLM, 384 dimensions |
| **Model Disk Cache** | ~80 MB | Stored in HuggingFace cache |
| **Cold Load Time** | 49.1 s | Loading PyTorch & model weights into memory |
| **Base Process RAM** | 17.6 MB | Before model import |
| **Loaded Model RAM** | 492.8 MB | Resident Set Size (RSS) |
| **Model RAM Delta** | **+475.3 MB** | ~48% of a 1 GB system memory budget |
| **Encoding Speed** | **4.35 ms / chunk** (217.6 ms for 50 chunks) | High throughput on single CPU core |
| **Dimension** | 384 | |

### PostgreSQL Vector Storage Findings
- **Status of pgvector Extension:** Querying `pg_available_extensions` on localhost:5432 returns `name='vector'` as **not available**.
- **Impact:** Running `CREATE EXTENSION vector;` fails with `extension "vector" is not available`.
- **Architectural Solution (Zero-Bloat Fallback):**
  - Store embeddings as `FLOAT8[]` (or binary/JSONB).
  - Use exact cosine similarity computed in Python on the top filtered metadata subset (top 30 candidate chunks pre-filtered by tenant, visibility, and recency in SQL).
  - If/when the operator installs `pgvector` C extension in production, column `embedding` seamlessly maps to `vector(384)` with HNSW indexing.
- **Memory Architecture:**
  - Load the model lazily **only in the background Celery worker process**.
  - The API / Web process never imports PyTorch/SentenceTransformers; search queries are embedded via worker tasks or a lightweight cached helper.

---

## 4. Recommendations for Operator (STOP 1)

1. **Slack Mode:** Confirm `SLACK_CONTEXT_MODE=transient` (default). No Slack messages stored; transient fetch of 15 recent messages into in-memory worker cache for up to 2 opted-in channels.
2. **Jira Mode:** Confirm `JIRA_CONTEXT_MODE=stored` (30-day retention, token-hashed webhooks, Fernet encryption).
3. **Gmail Mode:** Confirm `GMAIL_CONTEXT_MODE=stored` (private to mailbox owner, 30-day retention).
4. **Embedder Backend:** Use `all-MiniLM-L6-v2` loaded lazily in the worker; store 384-dim arrays with pre-filtered cosine similarity.
