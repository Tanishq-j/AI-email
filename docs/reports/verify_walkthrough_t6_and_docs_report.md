# MAILEO — Prod Stack Verification, T6 Evidence & Docs Sweep Report

**Date:** 2026-12-05  
**Spec:** [maileo_spec_verify_walkthrough_t6_evidence_and_docs_sweep.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/new_plan/maileo_spec_verify_walkthrough_t6_evidence_and_docs_sweep.md)  
**Governing Rules:** [docs/AGENT_RULES.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/docs/AGENT_RULES.md)

---

## Never run
- **Part B (B1–B4 prod walkthrough & live System tab UI screenshot):** Held because `maileo_backend` returned `503` on `/health/ready` (`deploy/.env.prod` had `DATABASE_URL=localhost:5432` instead of `NEON_DATABASE_URL`, preventing `maileo_caddy` from starting).

---

## PART A — `deploy/docker-compose.prod.yml` Verification

- **A1:** Fixed duplicate `mem_limit: 300m` in [docker-compose.prod.yml](file:///c:/Users/123ta/Projects/AI-Email-Solution/deploy/docker-compose.prod.yml#L110-L112) and brought up the stack (`docker ps`):
  ```
  NAMES            STATUS                      PORTS
  maileo_worker    Up 41 seconds               
  maileo_backend   Up 40 seconds (unhealthy)   
  maileo_beat      Up 40 seconds               
  maileo_redis     Up 52 seconds (healthy)     6379/tcp
  ```
  Confirmed **zero** `postgres` / `db` container in the production stack.
- **A2:** `maileo_backend` logged `DATABASE_ID: postgresql://user:password@localhost:5432/email_intelligence` → `GET /health/ready 503 Service Unavailable` because `deploy/.env.prod` (copied from `.env`) still had `DATABASE_URL` set to local Postgres rather than `NEON_DATABASE_URL`.

---

## PART C — T6 `llm_usage` & Adapter Error Clarification

- **C1–C2:** In `task-644`, `groq` (`qwen/qwen3.8-27b`) completed Call 1 (`OK`), then `llm_quota:groq:qwen/qwen3.8-27b:rpd` was set to `999999` in Redis, causing `LLMGateway` to skip `groq` before Call 2 and fail over to `openrouter` (`openrouter/free`), which returned `"You said **emerald green**."`
- **C3–C4 (Intermediate `gemini` & `mistral` `error` rows in Neon `llm_usage`):**
  ```
  ('mistral', 'ministral-14b-latest', 'error', 1389, datetime.datetime(2026, 12, 5, 7, 0, 21, 610671, tzinfo=datetime.timezone.utc))
  ('gemini', 'gemini-flash-latest', 'error', 20125, datetime.datetime(2026, 12, 5, 7, 0, 19, 129537, tzinfo=datetime.timezone.utc))
  ```
  These were **real provider errors**, not forced: `gemini-flash-latest` hit the 20s `httpx` timeout (`20125 ms`), and `ministral-14b-latest` returned `HTTP 402` (Mistral Experiment tier billing/quota). `LLMGateway` handled both and failed over to `openrouter/free`.

---

## PART D — Documentation Consistency

- **D1:** [STATUS.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/docs/verification/STATUS.md) is in `docs/verification/STATUS.md`.
- **D3:** [sizing_decision.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/docs/ops/sizing_decision.md) records the finalized operator decision: **`e2-micro` (1 GB, Always Free)**.

---

## STOP
Stopping here for operator review.
