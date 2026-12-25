# 11 — Talk Tracks, Whiteboard & Live Demo Script

> **30-Second Summary:** Ready-to-speak 30s/60s/3m pitches, a step-by-step whiteboard drawing script, a live demo walkthrough with fallbacks, 3 STAR stories, and a list of overclaiming phrases to avoid.

---

## 1. Pitches (First-Person, Natural)

### 30-Second Pitch
> *"Maileo is a multi-tenant AI email and workflow assistant I built with FastAPI, LangGraph, Celery/Redis, and PostgreSQL with pgvector. It ingests emails from Gmail and webhooks from Slack and Jira, classifies urgency and intent, retrieves encrypted company context locally using FastEmbed ONNX, and stages draft replies or actions for human approval—guaranteeing at-most-once execution and database-level tenant isolation."*

### 60-Second Pitch
> *"Teams get buried in unstructured emails—outages, scheduling, client escalations—where simple keyword rules break, but auto-sending LLM replies is too risky. I built Maileo to bridge that gap. A Celery Beat scheduler polls Gmail atomically using `SKIP LOCKED` and pushes only message IDs onto a 5-tier priority Redis queue. Workers run a 4-node LangGraph pipeline—identity, classifier, conditional RAG researcher, and planner—backed by a multi-provider LLM gateway across Groq, Gemini, and OpenRouter. For retrieval, we chunk and Fernet-encrypt data in Neon Postgres with `pgvector` and local 384-dim FastEmbed embeddings. Crucially, no email, calendar invite, or Jira ticket goes out without explicit user approval, and our `DirectExecutor` marks actions `dispatched` before calling APIs so retries never double-send."*

### 3-Minute Pitch
Add to the 60s pitch:
1. **Why we evolved the architecture:** *"Originally we used n8n for integrations, but n8n consumed ~250 MB+ RAM. To fit the entire stack on a free 1 GB GCP `e2-micro` VM, I moved Postgres to external Neon Serverless, replaced n8n with a lightweight `httpx` `DirectExecutor`, and baked the FastEmbed ONNX model solely into the Celery worker image—bringing total VM-local memory down to ~542 MiB."*
2. **Security & Testing:** *"We enforce `FORCE ROW LEVEL SECURITY` via a restricted `maileo_app` DB role, scrub PII before LLM calls, and wrap untrusted text in delimiters. We verified this with 131 automated pytest tests, 10 live container chaos scenarios (including killing workers mid-HTTP call and stopping Redis), and a 93.3% Recall@5 retrieval eval with zero privacy leaks."*

---

## 2. Whiteboard Script (Draw Left → Right)
1. **Left:** Draw *Sources* (Gmail, Slack, Jira) → *FastAPI + Celery Beat (`SKIP LOCKED`)*.
2. **Center-Top:** Draw *Redis 7* (5 queues: `critical > actions > pipeline > ingest > maintenance`, ID-only payloads, locks).
3. **Center:** Draw *Celery Worker* → *LangGraph* (`Identity` → `Classifier` → conditional `Researcher` → `Planner`) + *LLMGateway* (Groq → Gemini 8s → OpenRouter).
4. **Bottom:** Draw *Neon Postgres 18 + pgvector* (`FORCE RLS`, Fernet `content_enc`, `BAAI/bge-small-en-v1.5` 384d).
5. **Right:** Draw *User Approval (`POST /execute-draft/{id}` → `202`)* → *`DirectExecutor`* (`pending → dispatched → succeeded / outcome_unknown`) → *Gmail / Calendar / Slack / Jira*.

---

## 3. Live Demo Script (if asked to show it)
- **Setup:** `docker compose up -d` + `npm run dev -- --port 5173`.
- **Safe Public Flow (`http://localhost:5173/demo`):**
  1. Show `DemoSandbox` creating an isolated `demo_sessions` token (`POST /demo/session`).
  2. Submit a simulated inbound email (`POST /demo/{token}/simulate-inbound`) and show it queued/processed in `Session Activity`.
  3. Test outbound allowlist safety: `tcjexample@gmail.com` succeeds, while `stranger@example.com` is intercepted and redirected (`X-Demo-Allowlist: redirected`).
- **Fallback if network/LLM fails:** Show the `Step 4R` live evidence log (`docs/verification/step4r_live_evidence_2026-12-04.md`) and `phase_04.md`–`phase_09.md`.

---

## 4. Three STAR Stories
1. **Memory Optimization (`e2-micro` 1 GB VM):**
   - *S:* Running n8n + PyTorch + Postgres locally exceeded 1 GB RAM and risked OOM kills.
   - *T:* Fit the full production stack into a free 1 GB VM without losing reliability.
   - *A:* Offloaded Postgres to Neon, replaced n8n with `DirectExecutor`, switched to FastEmbed ONNX baked only into `worker`, and tuned `--max-memory-per-child=380000`.
   - *R:* Total VM RSS dropped to `523.9 MiB` idle / `594.8 MiB` peak.
2. **At-Most-Once Email Dispatch (`Step 4R R2`):**
   - *S:* If a worker crashes mid-HTTP call to Gmail, Celery's default retry would send the email twice.
   - *T:* Guarantee at-most-once execution for all outbound actions.
   - *A:* Enforced `(organization_id, idempotency_key)` uniqueness, transitioned `action_requests` to `'dispatched'` *before* calling `httpx`, and built `sweep_stuck_work` to mark hung rows `outcome_unknown`.
   - *R:* Verified via `docker kill` mid-HTTP call: exactly `1` stub call received and `0` duplicates on restart.
3. **Catching Silent DB Failures & Security Gaps in Audit:**
   - *S:* During full-project verification, `LLMGateway` was swallowing DB logging errors silently and `monitor.py` lacked auth.
   - *T:* Audit every route and DB constraint before deployment.
   - *A:* Exported all 80 OpenAPI paths to test unauth/cross-tenant access and audited all 32 `CHECK` constraints, fixing `monitor.py` auth, `gateway.py` `'fallback'` outcome + `WARNING` log, and `DirectExecutor` raw MIME allowlist parsing.
   - *R:* Closed 3 blockers and achieved `131 passed, 3 skipped` in pytest.

---

## 5. Phrases to Avoid vs. Safe Alternatives

| Avoid Saying | Say Instead |
| :--- | :--- |
| *"91.2% accuracy on 250 scenarios"* | *"93.3% Recall@5 (14/15 queries) with 0 privacy leaks on our retrieval eval, plus 131 automated tests."* |
| *"3-tier confidence router auto-sends at 0.85"* | *"All external sends require explicit human approval (`POST /execute-draft/{id}`) for safety."* |
| *"Hybrid pgvector + BM25 retrieval"* | *"pgvector cosine similarity + exponential recency decay + `+0.35` Jira-key link boost."* |
| *"PyMuPDF/OCR with 94% injection block rate"* | *"`pypdf` PDF text extraction, `redaction.py` secret scrubbing, and `<<<UNTRUSTED_CONTENT>>>` prompt isolation."* |
| *"100% bug-free / enterprise-compliant"* | *"Hardened with `FORCE RLS`, Fernet encryption, and append-only audit logs; here are the known gaps we're closing next."* |
