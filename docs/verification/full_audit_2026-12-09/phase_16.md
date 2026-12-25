# Phase 16 — Performance Sanity

**Date:** 2026-12-09  
**Status:** Done

---

## 16.1 Concurrent API Latency
```text
16.1 HEALTH_READY_CONCURRENT (n=40, c=20): all_200=True p50=389.6ms p95=598.4ms max=602.9ms
```

## 16.3 Container Memory Snapshot (`docker stats --no-stream`)
```text
NAME                          MEM USAGE / LIMIT     MEM %
ai-email-solution-backend-1   454.3MiB / 11.29GiB   3.93%
ai-email-solution-worker-1    210.2MiB / 11.29GiB   1.82%
ai-email-solution-beat-1      140.3MiB / 11.29GiB   1.21%
ai-email-solution-redis-1     9.723MiB / 11.29GiB   0.08%
```
*(Note: `backend-1` RSS is elevated here because `pytest` and `context eval` were executed inside the running `backend-1` container; `worker-1` `210.2 MiB`, `beat-1` `140.3 MiB`, `redis-1` `9.723 MiB` remain within the `e2-micro` budget.)*
