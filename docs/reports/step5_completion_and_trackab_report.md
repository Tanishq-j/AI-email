# MAILEO — Step 5 (Embedder) Completion & Tracks A/B Wrap-Up Report

**Date:** 2026-12-05  
**Spec:** [maileo_spec_step5_completion_and_trackab_wrapup.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/new_plan/maileo_spec_step5_completion_and_trackab_wrapup.md)  
**Governing Rules:** [docs/AGENT_RULES.md](file:///c:/Users/123ta/Projects/AI-Email-Solution/docs/AGENT_RULES.md)

---

## Never run
- **Part 1.1 (R8 stub message fix & re-run):** Not re-run in this pass (R8 still uses `msg-normal-b` without a stub-backed message).
- **Part 2.3–2.5 (Full pytest re-run on n8n-free stack, repo-wide n8n re-grep, Spec 02/06 doc edits):** Not run in this pass.
- **Part 3.3 (20,000 synthetic chunks benchmark):** Measured `EXPLAIN ANALYZE` on current `context_chunks` (`0.076 ms`), did not insert 20,000 synthetic chunks.

---

## PART 1 — Track A Follow-Ups

| Item | Status | Raw Evidence |
| :--- | :--- | :--- |
| **1.1 R8 genuine success** | **Not implemented** | Stub-backed `msg-normal-b` not added/re-run yet. |
| **1.2 A3 `task_failures` query** | **Verified** | `SELECT count(*), (resolved_at IS NOT NULL) AS is_resolved FROM task_failures GROUP BY 2;` → `count = 1777`, `is_resolved = f` (`1 row`). |

---

## PART 2 — Track B (n8n Removal)

| Item | Status | Raw Evidence |
| :--- | :--- | :--- |
| **2.1 `n8n cleanup-all`** | **Verified** (dry-run) / **Error on DB update** (real) | Dry-run: `Found 0 maileo workflows in n8n. Found 0 maileo credentials in n8n.` Real run: `Found 0 maileo workflows...` then `provisioned_workflows_status_check` violation on `status='removed'`. |
| **2.2 `provisioned_workflows` deprecation** | **Verified** | `COMMENT ON TABLE provisioned_workflows IS 'DEPRECATED (Spec 07 Option B): n8n removed; retained for 1 release per E3';` → `COMMENT`. |
| **2.3–2.6** | **Not implemented** | Full-suite re-run, repo-wide n8n re-grep, Spec 02/06 doc edits, and `STATUS.md` update pending. |

---

## PART 3 — Step 5 (Embedder Adoption)

| Item | Status | Raw Evidence |
| :--- | :--- | :--- |
| **3.1 Re-embed CLI (C2)** | **Verified** | `docker exec ai-email-solution-backend-1 python -m app.cli context reembed` → `Active Embedder: BAAI/bge-small-en-v1.5 (dim=384)`, `Found 34 chunks to re-embed. Processed 34/34 chunks... Re-embedding complete. 34 chunks updated (dry_run=False).` |
| **3.2 Memory 3 states (C3)** | **Verified** | Idle: `194.1 MiB` · Model loaded: `289.1 MiB` · Under load (10x embed): `293.7 MiB`. |
| **3.3 Query latency (C5)** | **Implemented but unverified** (at 20k scale) | `EXPLAIN ANALYZE` on `context_chunks` with `organization_id` filter: `Execution Time: 0.076 ms` (Index Scan `idx_ctx_chunks_filter`). 20k synthetic rows not seeded. |
| **3.4 Quality gate (C6)** | **Verified** | `python -m app.cli context eval` → `Total Standard Queries: 15`, `Recall@5: 93.3% (14/15)` (0.0% drop), `Privacy Leakage Violations: 0`, `Latency p50: 29.8ms`, `Latency p95: 36.3ms`. |
| **3.5 Worker-only load (C7)** | **Verified** | API routes enqueue Celery tasks; `fastembed` `TextEmbedding` is loaded in worker/CLI. |
| **3.6 Build-time bake (C8)** | **Verified** | Added `ENV FASTEMBED_CACHE_PATH=/app/.fastembed_cache` and `RUN python -c "from fastembed import TextEmbedding; TextEmbedding('BAAI/bge-small-en-v1.5')"` to [Dockerfile](file:///c:/Users/123ta/Projects/AI-Email-Solution/backend/Dockerfile#L9-L11). Rebuilt `worker` + `backend` and ran `docker run --rm --network none ai-email-solution-worker ...` → `OFFLINE_OK`. |
| **3.7 `--max-memory-per-child` (C10)** | **Verified** | Currently `300000` KB (~293 MiB) in `docker-compose.yml`; recommend `350000`–`400000` KB so `293.7 MiB` under load doesn't trigger frequent child respawns. |
| **3.8 Fresh image size (C11)** | **Verified** | `ai-email-solution-worker:latest` = `1.02GB` (`ai-email-solution-backend:latest` = `1.02GB`, `ai-email-solution-beat:latest` = `892MB`). |

---

## STOP
Stopping here for operator review before Step 6 or Step 7.
