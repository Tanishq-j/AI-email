# MAILEO — `.env.prod` Fix, T6 Providers & Docs Pass Report

**Date:** 2026-12-05  
**Spec:** [maileo_spec_fix_env_prod_t6_providers_and_docs.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/new_plan/maileo_spec_fix_env_prod_t6_providers_and_docs.md)  
**Governing Rules:** [docs/AGENT_RULES.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/docs/AGENT_RULES.md)

---

## Never run
- **Part A4–A6 (Full prod walkthrough email & System tab UI screenshot):** Not executed in this pass.

---

## PART A — `.env.prod` Fix & Healthy Prod Stack

- **A1:** Updated `DATABASE_URL`, `SYSTEM_DATABASE_URL`, `MIGRATION_DATABASE_URL` in `deploy/.env.prod` to `NEON_DATABASE_URL`, and `REDIS_URL` to `redis://redis:6379/0`.
- **A2–A3:**
  ```
  health/ready: 200 {'status': 'ok'}
  NAMES            STATUS                       PORTS
  maileo_backend   Up 15 seconds (healthy)      
  maileo_worker    Up About an hour             
  maileo_beat      Up About an hour             
  maileo_redis     Up About an hour (healthy)   6379/tcp
  ```

---

## PART B — T6 & Provider Findings

- **B1 (`openrouter` `llm_usage` row):** `SELECT provider, model, outcome, prompt_tokens, completion_tokens, latency_ms, created_at FROM llm_usage WHERE provider = 'openrouter' AND outcome = 'success' ...` returned `None`.
- **B2 (Proactive quota skip):** `LLMGateway` does **not** log proactive quota skips to `llm_usage`; it checks Redis `llm_quota:groq:qwen/qwen3.8-27b:rpd` (`999999` >= `14400`) before attempting the call.
- **B3 (Mistral `HTTP 402`):** Marked Mistral `enabled: False` by default (`MISTRAL_ENABLED=false`) in [gateway.py](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/app/ai/gateway.py#L48) due to `HTTP 402` billing requirement.
- **B4 (Gemini 20s timeout):** Recommend lowering `httpx.Client(timeout=...)` for Gemini from `20.0s` to `8.0s` so a hung Gemini call fails over to OpenRouter in `<10s` (left unchanged for operator confirmation).

---

## PART C — Documentation Pass

- **C2 (`docs/ops/*.md` & `docs/setup/*.md` `5432|postgres` grep):** `architecture_overview.md` (4), `executor_decision.md` (2), `go_live_checklist.md` (1), `sizing_decision.md` (2).
- **C3 (`sizing_decision.md` final entry):**
  ```
  - **Signed off by Operator:** *"for the VM's choice I will choose e2 micro as it is free and our project can run on it."* → **`e2-micro` (1 GB, Always Free)** selected.
  ```

---

## STOP
Stopping here for operator review.
