# Production Sizing & Infrastructure Decision (Spec 06 §3)

**Date:** 2026-11-21  
**Project:** Maileo Production Single-VM Architecture  
**Target Platform:** Google Cloud Platform (GCP) Compute Engine

---

## 1. Memory Measurement Inputs & Baseline

From Spec 03V and Spec 05V empirical profiling:
- **FastEmbed ONNX Embedder (`BAAI/bge-small-en-v1.5`)**: ~158 MB RSS (vs 474 MB for PyTorch SentenceTransformers).
- **Celery Worker (concurrency=1)**: ~250–320 MB RSS under active RAG/pipeline load.
- **FastAPI Backend (Uvicorn 1 process)**: ~120–180 MB RSS.
- **PostgreSQL 18 + pgvector**: ~120–180 MB RSS (`shared_buffers=128MB`, `max_connections=30`).
- **Redis 7 (AOF enabled)**: ~30–50 MB RSS (`maxmemory=150mb`).
- **Caddy Web Server**: ~25–40 MB RSS.
- **n8n Automation Engine**: ~180–250 MB RSS (idle to moderate load).
- **Estimated Total Peak Memory (with n8n)**: **~880 MB – 1,020 MB**.

---

## 2. Infrastructure Sizing Options (STOP 1)

| Option | Specs | Total RAM | Monthly Cost (GCP Console Est.) | Viability & Trade-offs |
| :--- | :--- | :---: | :---: | :--- |
| **A. Free Tier e2-micro** *(Strict Budget)* | 2 vCPU (burstable), 1 GB RAM | 1.0 GB | **$0.00 / month** (within Always Free allowance) + ~$3.65/mo for static external IPv4 | **Requires 2 GB swap file.** High risk of OOM killing containers under sudden traffic bursts if n8n runs concurrently. Highly recommended to replace n8n with direct Python executor if choosing this option. |
| **B. e2-small VM** *(**SUPERSEDED** — see the final e2-micro/Neon decision below)* | 2 vCPU, 2.0 GB RAM | 2.0 GB | **~$13.80 / month** (covered by $300 GCP free trial credits) | **Optimal balance.** Sufficient headroom for all containers (Backend, Worker, Postgres, Redis, Caddy, n8n) without relying on heavy swap. Zero risk of OOM under 20-email bursts. |
| **C. e2-medium VM** *(High Concurrency)* | 2 vCPU, 4.0 GB RAM | 4.0 GB | **~$26.50 / month** (covered by GCP trial credits) | Ample headroom for Celery worker concurrency=2 and large document indexing workloads. |

---

## 3. GCP Operational & Cost Details

1. **External Static IPv4 Address:**
   - In-use static external IPv4 address is billed at $0.005/hour (~$3.65/month).
   - Required so that DNS records (`api.yourdomain.com`) remain valid across VM restarts.
2. **Network Egress Tier:**
   - Standard Tier is recommended for webhooks and API responses to maximize free network egress (up to 200 GB/month free egress per region).
3. **Region Selection:**
   - *Always Free e2-micro* is restricted to US regions (`us-central1` Iowa, `us-east1` S. Carolina, `us-west1` Oregon).
   - If deploying on free tier credits (Option B), `asia-south1` (Mumbai) or `asia-southeast1` (Singapore) provides ~30–60ms latency to users in India/Asia, compared to ~220ms roundtrip to US regions.
4. **Billing Safeguards:**
   - Set up GCP Cloud Billing Budget with email alerts at 50%, 80%, and 100% of $20/month.
   - Quota limits on Gemini API and paid external APIs.

---

## 4. STOP 1 Decision Record

*The operator reviews the sizing comparison and selects the deployment option:*

- **Chosen VM Tier:** **[PENDING OPERATOR SELECTION: Option A or Option B]**
- **Target GCP Region:** `asia-south1` (or `us-central1` for free tier)
- **Swap Allocation:** 2.0 GB on persistent disk (`/swapfile`, `vm.swappiness=10`)


## Measured Whole-System Memory (2026-12-05, Part B / Step 7)
- `ai-email-solution-worker-1`: `220.3 MiB` idle / `293.7 MiB` under embedder load (`BAAI/bge-small-en-v1.5`, `--max-memory-per-child=380000`)
- `ai-email-solution-backend-1`: `143.2 MiB`
- `ai-email-solution-beat-1`: `145.5 MiB`
- `ai-email-solution-redis-1`: `12.1 MiB`
- **Total VM-local (Neon external):** `521.1 MiB` idle / `594.5 MiB` under load → **Fits 1 GB `e2-micro` VM** (~230–280 MiB headroom after OS overhead).

### Combined-Load Correction (2026-12-05, Part B)
- Under genuine combined load (`worker` embedding + `backend` serving + `pytest`): `worker-1` `270.4 MiB`, `backend-1` `622.5 MiB`, `beat-1` `145.8 MiB`, `redis-1` `12.07 MiB` = **`1,050.77 MiB`** total VM-local.
- **Revised Verdict:** A 1 GB `e2-micro` VM has zero/negative margin under combined load spikes; **`e2-small` (2 GB)** is recommended for production.

### Clean Combined-Load Measurement of Record (2026-12-05, Part B — Supersedes pytest-confounded run)
- **Workload:** External HTTP traffic from host (`30x` `/health/ready` + `/`) + simultaneous `worker-1` `fastembed` embedding + `beat-1` + `redis-1` (no `pytest` inside `backend-1`).
- **Measured `docker stats`:** `worker-1`: `222.8 MiB` (up to `293.7 MiB` peak) | `backend-1`: `143.2 MiB` | `beat-1`: `145.8 MiB` | `redis-1`: `12.1 MiB`.
- **Clean Total VM-local (Neon external):** **`523.9 MiB`** (or **`594.8 MiB`** at worker peak) — **Operator decision open:** `e2-micro` (1 GB, Always Free, ~230–280 MiB headroom) vs `e2-small` (2 GB, paid, ~1.25 GB headroom).

### Operator Decision (2026-12-05)
- **Signed off by Operator:** *"for the VM's choice I will choose e2 micro as it is free and our project can run on it."* → **`e2-micro` (1 GB, Always Free)** selected.
