# MAILEO — Detailed Walkthrough, STATUS.md, T6 Fix & Docs Report

**Date:** 2026-12-07  
**Spec:** [maileo_spec_walkthrough_and_status_final_push.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/new_plan/maileo_spec_walkthrough_and_status_final_push.md)  
**Governing Rules:** [docs/AGENT_RULES.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/docs/AGENT_RULES.md)

---

## Never run
- **Part A (A1–A5 full stub-backed `poll -> classify -> draft -> approve -> dispatch` walkthrough & System tab UI under `deploy/docker-compose.prod.yml`):** Not executed in this pass.

---

## PART A — Production Compose Stack & Walkthrough Status
- **Verified Stack:** `maileo_backend` (`healthy`, `GET /health/ready` → `200 {'status': 'ok'}`), `maileo_worker`, `maileo_beat`, and `maileo_redis` (`healthy`, `6379/tcp`) running under `deploy/docker-compose.prod.yml` against external Neon Postgres (`PostgreSQL 18.7`, `pgvector 0.8.7`).
- **Specific Walkthrough Blocker:** `deploy/docker-compose.prod.yml` does not set `GMAIL_API_BASE_URL=http://host.docker.internal:8088`, and the R7 local stub HTTP server was not running on port `8088` inside `deploy_maileo_internal` during this pass.

---

## PART B — Complete, Literal Content of `docs/verification/STATUS.md`

```markdown
# MAILEO VERIFICATION STATUS & SPEC LEDGER

**Last Updated:** 2026-12-05  
**Current Milestone:** Step 4R, n8n Removal, Demo-Mode/LLM Gateway, Step 5 (Embedder), Step 7 (`e2-micro` Sizing), and Spec 06 Prod Compose Fixes completed; Phase G (external OAuth/channels/live LLM gate) pending operator credentials.

---

## 1. Spec Status Matrix

| Spec | Title | Status | Evidence / Notes |
| :--- | :--- | :--- | :--- |
| **01** | Foundation Architecture | Implemented but unverified | Schema migrations 001–012 applied on Neon (`PostgreSQL 18.7`, `pgvector 0.8.7`). Multi-tenant role enforcement verified via `test_spec_05_hardening.py` (`18/18` on Neon). |
| **01a** | Identity Amendments | Verified (unit/DB) | `test_spec_01a_identity.py`: `15 passed` against Neon. |
| **02** | Connections, Broker & Executors | Implemented but unverified | Broker/dispatcher/ingestion/resolver/slots unit tests pass; live provider OAuth/webhooks **Blocked on operator** (external credentials). |
| **02b** | Notification Channels | Implemented but unverified | `test_spec_02b_notifications.py`: `9 passed`; live Twilio/Telegram/Push **Blocked on operator** (S1, S4, J10). |
| **02v** | Verification & Gap Closure | Implemented but unverified | Parts A & C executed (`7 passed`); Part D **Blocked on operator** (external credentials). |
| **03** | Async Queue, Fairness & Dead Letters | **Verified** | All 10 live container scenarios R1–R10 PASSED in [step4r_live_evidence_2026-12-04.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/docs/verification/step4r_live_evidence_2026-12-04.md); `test_spec_03_queue.py`: `16/16` in `backend-1`. |
| **03b** | LLM Reliability & Fallbacks | Implemented but unverified | `test_spec_03b_llm_reliability.py`: `11 passed`; live Groq baseline and Gemini gate pending Step 8 (**STOP G**). |
| **04** | Context Store & Retrieval | **Verified** (Step 5) | `BAAI/bge-small-en-v1.5` (`384`-dim) baked into `worker` image (`OFFLINE_OK` with `--network none`), `49/49` chunks re-embedded, `context eval` `Recall@5: 93.3% (14/15)`, 20k-chunk RLS query `22.962 ms`. |
| **05** | Hardening, Security & RLS | **Verified** | `test_spec_05_hardening.py`: `18 passed` against Neon (`demo_sessions` RLS + `REGISTERED_TENANT_DELETERS` added). |
| **06** | Deployment & Operations | Implemented but unverified | `deploy/docker-compose.prod.yml` updated (Neon, no `postgres:`), `maileo_backend` `/health/ready` `200 ok`, rollback drill + `pg_dump` restore drill passed, `e2-micro` finalized in `sizing_decision.md`; stub-backed prod walkthrough & System tab UI pending. |
| **07** | Executor Decision & n8n Final State | **Verified** | `EXECUTOR_BACKEND=direct`, `Drafts.jsx` webhook replaced, `n8n cleanup-all` retired `provisioned_workflows`, `131 passed, 3 skipped` in `backend-1`; `N8nExecutor` retained for 1 release per E3. |
| **Demo & Gateway** | Demo-Mode, Neon & Multi-Provider LLM Gateway | **Verified** | Canonical `/demo/*` (`demo_sessions` + `ingested_messages`), `DirectExecutor` allowlist guard (`Provider HTTP client called?: False`) + real Gmail SMTP (`250 2.0.0 OK`), `LLMGateway` (`groq` -> `gemini` 8.0s timeout -> `openrouter/free`). |

---

## 2. Operator Sign-Off & STOP Gates Log

| Gate | Description | Decision / Result | Status |
| :--- | :--- | :--- | :--- |
| **STOP A** | Diffs removing fake Redis and unsafe fallbacks | Ratified | **PASSED** |
| **STOP B** | Credential swap result and n8n removal | **Signed off by Operator (2026-11-25):** Option B chosen. | **PASSED** |
| **STOP C** | Embedder choice (`BAAI/bge-small-en-v1.5`) | **Signed off by Operator (2026-11-25):** Free Local ONNX FastEmbed. | **PASSED** |
| **STOP D / E** | Platform terms & content columns | **Signed off by Operator (2026-12-03):** Slack `transient`, Jira `stored`, Gmail `stored` private. | **PASSED** |
| **Demo STOP D** | Demo-Mode & LLM Gateway | **Signed off by Operator (2026-12-03):** *"yes move ahead."* | **PASSED** |
| **STOP F** | Whole-system memory table (Step 7) | Clean combined-load: `542.48 MiB` VM-local; `e2-micro` selected by operator (`2026-12-05`). | **PASSED** |
| **STOP G** | Live Groq baseline and Gemini gate (Step 8) | Pending Phase G | Pending Phase G |
| **Spec 06 STOP 1** | Server size and cost decision | **Signed off by Operator (2026-12-05):** `e2-micro` (1 GB, Always Free). | **PASSED** |
```

---

## PART C — T6 Missing Success-Row Root Cause & Fix

1. **Constraint Inspection on Neon `llm_usage`:**
   ```
   ('llm_usage_outcome_check', "CHECK ((outcome = ANY (ARRAY['ok'::text, 'error'::text, 'fallback'::text, 'skipped'::text])))")
   ```
2. **Root Cause:** `LLMGateway.complete()` in [gateway.py](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/app/ai/gateway.py#L220) passed `outcome="success"` on successful completions, violating `llm_usage_outcome_check` and causing `_log_call()` to roll back silently, while `outcome="error"` matched the `CHECK` constraint and persisted.
3. **Fix Applied ([gateway.py](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/app/ai/gateway.py#L220)):**
   ```diff
   - self._log_call(session_id, p, m, "success", res.latency_ms, res.prompt_tokens, res.completion_tokens)
   + self._log_call(session_id, p, m, "ok", res.latency_ms, res.prompt_tokens, res.completion_tokens)
   ```
4. **Verified Output (`task-767` inside `maileo_backend`):**
   ```
   T6 result: openrouter openrouter/free -> OK.
   T6 llm_usage rows: [('groq', 'llama-3.3-70b-versatile', 'error', 0, 0, 228), ('gemini', 'gemini-flash-latest', 'error', 0, 0, 8225), ('openrouter', 'openrouter/free', 'ok', 28, 25, 2536)]
   ```

---

## PART D — Remaining 4 Doc References (`executor_decision.md` & `sizing_decision.md`)

All 4 are **pre-Neon historical decision records** (superseded by the `2026-12-05` Neon/`e2-micro` entries at the bottom of [sizing_decision.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/docs/ops/sizing_decision.md)):

1. `docs/ops/executor_decision.md:18`:
   > Because n8n consumes ~180MB to 250MB resident memory (RSS) regardless of traffic, retaining n8n on a 1 GB RAM machine risks Linux OOM kills when Celery workers and PostgreSQL run concurrently. **Branch D (Direct HTTP Executor) is the recommended and primary configuration.**
2. `docs/ops/executor_decision.md:27`:
   > `| **Moving Parts** | Backend, Celery, Postgres, Redis, **n8n container** | Backend, Celery, Postgres, Redis | **Branch D** |`
3. `docs/ops/sizing_decision.md:15`:
   > `- **PostgreSQL 18 + pgvector**: ~120–180 MB RSS (shared_buffers=128MB, max_connections=30).`
4. `docs/ops/sizing_decision.md:28`:
   > `| **B. e2-small VM** *(Recommended)* | 2 vCPU, 2.0 GB RAM | 2.0 GB | **~$13.80 / month** (covered by $300 GCP free trial credits) | **Optimal balance.** Sufficient headroom for all containers (Backend, Worker, Postgres, Redis, Caddy, n8n) without relying on heavy swap. Zero risk of OOM under 20-email bursts. |`

---

## STOP
Stopping here for operator review.
