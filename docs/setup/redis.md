# Redis Setup and Operational Standard (Spec 03 §4)

This document details the configuration, persistence, and key-namespacing standard for Maileo's Redis broker and cache layer.

---

## 1. Instance Configuration

Redis serves as both the Celery message broker and the ephemeral caching/rate-limiting store.

```ini
# Memory bounds
maxmemory 150mb
maxmemory-policy noeviction

# AOF persistence for crash-safety
appendonly yes
appendfsync everysec

# Port & bind (Docker internal network, never exposed publicly)
bind 0.0.0.0
port 6379
```

### Policy Justification
- `noeviction`: Memory exhaustion must reject incoming writes rather than silently evicting in-flight queue payloads or locks.
- `appendfsync everysec`: Provides an optimal trade-off between write throughput and disaster-recovery persistence (maximum 1 second of queue data loss on hard power cut).

---

## 2. Key Namespacing Standard

Every key written to Redis must adhere to one of the sanctioned prefixes:

| Prefix | Usage | Mandatory TTL | Notes |
| :--- | :--- | :--- | :--- |
| `celery:` | Celery internal queue lists & metadata | Managed by Celery | Default broker namespace |
| `lock:` | Distributed mutexes (e.g., Gmail poll overlap) | Yes (e.g. 120s) | In-process fallback allowed |
| `oauth:state:` | Temporary PKCE / CSRF tokens | Yes (10 min) | Cleaned on callback |
| `cache:` | Service caches (calendar free/busy) | Yes (45s max) | Size capped at 64KB |
| `rl:` | Token bucket rate limiters | Yes (dynamic) | Key: `rl:{platform}:{connection_id}` |
| `fair:` | Per-org concurrency counters | Yes (300s safety) | Key: `fair:{org_id}:{kind}` |
| `worker:` | Worker heartbeat & cluster health | Yes (90s) | Key: `worker:heartbeat` |

---

## 3. Local Development Fallback
When running locally on Windows without Docker Desktop, `backend/app/database.py` seamlessly falls back to `fakeredis[lua]` (with `lupa` 2.8 for full Lua script execution). In production, a standard Redis 7+ container is used.
