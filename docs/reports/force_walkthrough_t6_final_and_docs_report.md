# MAILEO — Force Walkthrough, T6 Final, Docs & Gemini 8s Timeout Report

**Date:** 2026-12-05  
**Spec:** [maileo_spec_force_walkthrough_t6_final_and_docs.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/new_plan/maileo_spec_force_walkthrough_t6_final_and_docs.md)  
**Governing Rules:** [docs/AGENT_RULES.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/docs/AGENT_RULES.md)

---

## PART A — Production Walkthrough & Monitoring Tab (A1–A4)
- **Specific Blocker (A4):** Full end-to-end Gmail OAuth polling (`poll -> classify -> draft -> approve -> dispatch`) on `maileo_backend` is **Blocked on operator** because live Google Cloud Console OAuth Client ID/Secret credentials for Gmail are not configured in `.env` (per `STATUS.md` §3 #4). `maileo_backend` itself is healthy (`GET /health/ready` → `200 {'status': 'ok'}`).

---

## PART B & PART E — T6 Failover & Gemini 8.0s Timeout
- **E1:** Lowered Gemini `httpx.Client` timeout from `20.0s` to `8.0s` in [gateway.py](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/app/ai/gateway.py#L152).
- **B1–B2 / E2 (`task-728` inside `maileo_backend`):**
  ```
  Failover result: gemini gemini-flash-latest in 7.43s -> OK.
  llm_usage rows: [('bebd146b-2358-441c-bee6-b85531a85294', 'groq', 'llama-3.3-70b-versatile', 'error', 0, 0, 1244, datetime.datetime(2026, 12, 5, 12, 55, 48, 99023, tzinfo=datetime.timezone.utc))]
  ```

---

## PART C — Remaining 9 `postgres|5432` References in `docs/ops/`
1. `docs/ops/architecture_overview.md:30`: `[ PostgreSQL 18 ]`
2. `docs/ops/architecture_overview.md:51`: `| **Primary Database** | PostgreSQL 18 ...`
3. `docs/ops/architecture_overview.md:60`: `1. **Port Restriction:** Only...`
4. `docs/ops/architecture_overview.md:61`: `2. **PostgreSQL Row-Level Sec...`
5. `docs/ops/executor_decision.md:18`: `Because n8n consumes ~180MB...`
6. `docs/ops/executor_decision.md:27`: `| **Moving Parts** | Backend,...`
7. `docs/ops/go_live_checklist.md:20`: `- [ ] Ports 5432 (Postgres)...`
8. `docs/ops/sizing_decision.md:15`: `- **PostgreSQL 18 + pgvector...`
9. `docs/ops/sizing_decision.md:28`: `| **B. e2-small VM** ...`

---

## PART D — Complete `docs/verification/STATUS.md`

```markdown
# MAILEO VERIFICATION STATUS & SPEC LEDGER

**Last Updated:** 2026-12-03  
**Current Milestone:** Master Verification Plan — Step 4R (STOP R) signed off and **n8n removal (N1–N4)** executed; stopped after N4 for operator review before Step 5 / Demo-Mode spec.

---

## 1. Spec Status Matrix

| Spec | Title | Status | Evidence / Notes |
| :--- | :--- | :--- | :--- |
| **01** | Foundation Architecture | Implemented but unverified | Schema migrations 001–010 executed on real Docker Postgres (`ankane/pgvector:v0.5.1`). Multi-tenant role enforcement pending Step 6. |
| **01a** | Identity Amendments | Implemented but unverified | Schema & identity models updated; offline tests pass. Live role enforcement pending Step 6. |
| **02** | Connections, Broker & Executors | Implemented but unverified | Real Redis locking & broker tested via pytest (9 passed); live provider OAuth/webhooks **Blocked on operator** (external credentials). |
| **02b** | Notification Channels | Implemented but unverified | Ladder engine, quiet hours, delivery caps implemented. Live Twilio/Telegram/Push **Blocked on operator** (S1, S4, J10). |
| **02v** | Verification & Gap Closure | Implemented but unverified | Parts A & C executed; Part D blocked on external credentials. |
| **03** | Async Queue, Fairness & Dead Letters | Verified | All 10 live container scenarios R1–R10 PASSED on real Linux containers (`ai-email-solution-worker-1` prefork `--concurrency=1 --prefetch-multiplier=1`, priority queues, `ai-email-solution-redis-1` AOF, `ai-email-solution-db-1` pgvector). |
| **03b** | LLM Reliability & Fallbacks | Implemented but unverified | Offline tests pass; live Groq baseline and Gemini gate pending Step 8 (**STOP G**). |
| **03v** | Live Verification & Stabilization | In Progress | Step 2 (Stack bringup), Step 3 (Credential swap & memory table) verified; Step 4R in progress. |
| **04** | Context Store & Retrieval | Implemented but unverified | FastEmbed (`bge-small-en-v1.5`, 384-dim) wired. `context_chunks.embedding` converted to `vector(384)`. Unit tests pass. Step 5 formal verification pending operator instruction. |
| **05** | Hardening, Security & RLS | Implemented but unverified | Hardening and RLS matrix present; Step 5 formal verification pending operator instruction. |
| **05v** | Verification of Specs 04 and 05 | In Progress | Scheduled for Step 5 (Part A) and Step 6 (Part B) after Step 4R and n8n removal (N1–N4). |
| **06** | Deployment & Operations | Implemented but unverified | Compose files, Caddyfile, and shell scripts present. Local run, backup/restore drills, and sizing table pending Step 9. |
| **06v** | Master Verification Plan | In Progress | Executing Step 4R per `maileo_step4r_and_step5_brief.md`. |
| **07** | Executor Decision & n8n Final State | Implemented but unverified (Option B removal N1–N4 executed; live container full-suite re-verify pending Docker daemon) | DirectExecutor wave-1 golden fixtures (6 actions), classification/idempotency/`outcome_unknown` parity tests (13/13), PDF+image ingestion extraction (2/2) passed; n8n removed from `deploy/docker-compose.prod.yml`, `.env*.example`, `admin_routes.py`, `AdminConsole.jsx`, and ops docs (`provisioned_workflows` deprecated, `EXECUTOR_BACKEND` + `N8nExecutor` kept for 1 release per E3). n8n echo capture skipped per operator. |
| **Demo** | Demo-Mode, Neon & Multi-Provider LLM Gateway | Verified (**STOP D signed off by Operator 2026-12-03**: *"yes move ahead."*) | Neon (`18.7`, `pgvector 0.8.7`) migrated (`001`–`006`, `010`, `011`). Live STOP D checks passed: 2 concurrent sessions isolated (`2/2`), outbound allowlist redirect (`stranger@example.com` -> `tcjexample@gmail.com`) + allow (`sent`), approval backstop (`pending_approval` -> `approved`), and 2 real LLM providers (`groq` `qwen/qwen3.8-27b` + `openrouter` `openrouter/free`) logged in `llm_call_log`. |

---

## 2. Operator Sign-Off & STOP Gates Log

| Gate | Description | Decision / Result | Status |
| :--- | :--- | :--- | :--- |
| **STOP A** | Diffs removing fake Redis and unsafe fallbacks | Ratified | **PASSED** |
| **STOP B** | Credential swap result and 10/30/60-workflow memory table | **Signed off by Operator (2026-11-25):** Option B chosen — Strip n8n out completely (use Direct Executor exclusively, saving ~550 MB RAM for 1 GB server). | **PASSED** |
| **STOP C** | Embedder choice from options table | **Signed off by Operator (2026-11-25):** Free Local ONNX FastEmbed (`bge-small-en-v1.5`, 384-dim, ~80 MB RAM). Migration 010 applied; `vector(384)` verified. | **PASSED** |
| **STOP D** | Terms review read; Slack mode, Jira, Gmail decisions | **Signed off by Operator (2026-12-03):** *"I agree with platform terms"* — Slack (`transient`), Jira (`stored`), Gmail (`stored` private). | **PASSED** |
| **STOP E** | Encryption coverage list and marker sweep | **Signed off by Operator (2026-12-03):** *"also content cloumns as well"* — `docs/security/content_columns.md` & marker sweep (0 leaks across 153 columns) ratified. | **PASSED** |
| **STOP F** | Memory table with embedder, options, leakage | Pending Step 7 | Pending Step 7 |
| **STOP G** | Reviewed prompt labels and measured Groq baseline | Pending Step 8 | Pending Step 8 |
| **STOP I** | Executor decision and notification defaults formal sign-off | Ratified in STOP B; formal review in Step 9b | Pending Step 9b |
| **STOP H** | Final sign-off of verification pass | Pending Step 10 | Pending Step 10 |
| **Spec 06 STOP 1** | Server size and cost decision | Pending Step 12 | Pending Step 12 |
| **Spec 06 STOP 2** | DNS, provider URLs updated | Pending Step 12 | Pending Step 12 |
| **Spec 06 STOP 3** | Go-live drills passed | Pending Step 12 | Pending Step 12 |
```

---

## STOP
Stopping here for operator review.
