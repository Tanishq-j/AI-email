# Action Executor Architectural Decision (Spec 07 Part 3)
**Date:** 2026-12-03  
**Decision:** Choose **Branch D (Direct HTTP Executor)** — **n8n removed from runtime stack (Option B, STOP B)**  
**Status:** Ratified by Operator (STOP B)  
**Reference:** Spec 07 §4, §6 (Supersedes Spec 02 §10 n8n provisioning/runtime and Spec 06 n8n container sections)

---

## 1. Executive Summary

Maileo provides two implementations of the `ActionExecutor` interface:
1. `N8nExecutor`: Dispatches via internal webhooks to an n8n container acting as a thin proxy.
2. `DirectExecutor`: Dispatches directly via `httpx` from the Maileo backend/worker to provider APIs with broker-held access tokens.

Per the decision rules of Spec 07 §4:
> *On the free 1 GB machine, **remove n8n** unless the measured whole-system total with n8n stays under about 85% of RAM during a 20-email burst.*

Because n8n consumes ~180MB to 250MB resident memory (RSS) regardless of traffic, retaining n8n on a 1 GB RAM machine risks Linux OOM kills when Celery workers and PostgreSQL run concurrently. **Branch D (Direct HTTP Executor) is the recommended and primary configuration.**

---

## 2. Comparison Matrix

| Factor | Branch N (Keep n8n) | Branch D (Direct Executor) | Advantage |
| :--- | :--- | :--- | :--- |
| **Memory Footprint** | ~220 MB idle, >280 MB under load | **0 MB additional** (runs inside existing worker) | **Branch D (+220MB saved)** |
| **Moving Parts** | Backend, Celery, Postgres, Redis, **n8n container** | Backend, Celery, Self-hosted Postgres *(**SUPERSEDED** — moved to external Neon Postgres)*, Redis | **Branch D** |
| **Token Storage** | Stored in Maileo DB **and synced to n8n DB** | **Maileo DB only**; ephemeral in RAM during call | **Branch D (Zero secondary storage)** |
| **Connection Speed** | ~1.5s - 3s (provisions 4-6 workflows/credentials via REST API) | **<10ms** (no-op provisioning) | **Branch D** |
| **Workflow Sprawl** | N connections × M capabilities = tens of workflows | **0 workflows** | **Branch D** |
| **Execution Latency** | +35ms per request (extra hop + n8n JSON serialize) | **Direct to provider** (single hop) | **Branch D** |
| **Failure Surface** | Webhook secret desync, n8n DB corruption, upgrade breaks | Standard HTTP client errors | **Branch D** |

---

## 3. Configuration & Migration

- **Flag:** `EXECUTOR_BACKEND=direct` (default)
- **Fallback:** Setting `EXECUTOR_BACKEND=n8n` re-enables `N8nExecutor` without any code changes.
- **Cleanup:** `python -m app.cli n8n cleanup-all` removes all `maileo/` workflows and credentials from any existing n8n instance.
- **Outcome Certainty:** Both executors guarantee identical contract semantics:
  - Connection/DNS errors before send are retried safely (`ExecutorUnavailableError`).
  - Read/write timeouts after send result in `outcome_unknown` for non-idempotent write actions (`ExecutorPostSendError`).
