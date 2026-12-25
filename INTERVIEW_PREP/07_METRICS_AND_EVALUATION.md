# 07 — Metrics and Evaluation

> **30-Second Summary:** Everything measured with real runs in the repo (`93.3% Recall@5`, `0` privacy leaks, `131/131` tests, `10/10` Step 4R live chaos scenarios, `523.9 MiB` VM RSS), what those numbers prove, what they don't prove, and how to expand evaluation next.

---

## 1. Verified Metrics Ledger

| Metric | Measured Value | Source / Command | What It Proves | What It Does NOT Prove |
| :--- | :--- | :--- | :--- | :--- |
| **RAG Recall@5** | `93.3%` (`14/15`) | `python -m app.cli context eval` (`tests/context_eval/fixtures.jsonl`) | FastEmbed 384d + `pgvector` + recency/link ranking retrieves expected docs on 14/15 fixture queries. | Generalization to 100+ queries or Slack/Jira multi-hop queries (`CI-10`). |
| **RAG Privacy Leakage** | `0` violations | `python -m app.cli context eval` | Cross-user private Gmail, cross-tenant org isolation, and injection gating hold on eval fixtures. | Absence of bugs in untested new endpoints. |
| **RAG Query Latency** | `p50: 35.8ms`, `p95: 57.3ms` (`22.96ms` @ 20k chunks) | `context eval` & 20k-chunk `EXPLAIN ANALYZE` (`handoff.md` §7.1) | Sub-60ms retrieval even with RLS filtering at 20k chunks. | Latency at 1M+ chunks without HNSW tuning. |
| **Automated Test Suite** | `131 passed, 3 skipped` | `pytest --tb=short -q` in `backend-1` | Identity, RLS (`18/18` on Neon), broker, slots, ingestion, notifications, queue, LLM schemas, `DirectExecutor` pass. | Live OAuth UI flows (tested separately in Phases 4–6). |
| **Live Queue Chaos (Step 4R)** | `10/10` scenarios (`R1–R10`) | `scripts/run_step4r_scenarios.py` | Priority order, `docker kill` mid-dispatch at-most-once, `SKIP LOCKED`, ID-only Redis, AOF survival, fairness (`3.03s` Org B), Redis fail-closed. | Long-duration 30-min soak stability (`8.6` deferred). |
| **Live LLM Latencies** | Groq `426ms`; OpenRouter `1507–1909ms`; Gemini `8.0s` timeout | `LLMGateway` live run (`phase_09.md`) | Live multi-provider failover and 8.0s Gemini timeout work against real APIs. | Accuracy across 250 labeled classification scenarios. |
| **API Concurrency Latency** | `p50: 389.6ms`, `p95: 598.4ms` (`n=40, c=20`) | `/health/ready` load test (`phase_16.md`) | FastAPI + DB + Redis readiness holds under 20 concurrent callers. | Sustained high-QPS write throughput. |
| **VM Memory Footprint** | `523.9 MiB` idle / `594.8 MiB` peak (`e2-micro` 1 GB) | `docker stats --no-stream` (`sizing_decision.md`) | Entire stack fits in 1 GB RAM with ~230–280 MiB headroom. | Memory under `--concurrency > 1`. |

---

## 2. Evaluation Plan (What You Would Measure Next)
1. Expand `tests/context_eval/fixtures.jsonl` from `15` to `50+` queries covering Slack, Jira, PDFs, and ambiguous queries.
2. Build a `250`-email labeled classification & schema-retry benchmark script logging confusion matrix, joint intent+urgency accuracy, and first-attempt vs. retry Pydantic pass rate.
3. Run a 30-minute soak test (`8.6`) monitoring RSS growth and Celery worker respawns.
