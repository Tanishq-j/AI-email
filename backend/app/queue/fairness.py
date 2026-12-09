"""
Per-Organization Fairness Controls (Spec 03 §8.1)
=================================================

Prevents one high-volume organization from starving others by bounding
in-flight work per organization in Redis.
Key pattern: fair:{org_id}:{kind} (e.g. kind='pipeline' or 'dispatch')
Default limit: ORG_MAX_INFLIGHT_PIPELINE (default 2)
TTL safety: 300s (frees leaked slots if a worker crashes)
"""

import os
from contextlib import contextmanager
from typing import Optional
import redis

DEFAULT_MAX_INFLIGHT = int((os.getenv("ORG_MAX_INFLIGHT_PIPELINE") or "2"))
DEFAULT_SLOT_TTL = int((os.getenv("FAIRNESS_SLOT_TTL") or "300"))

LUA_ACQUIRE = """
local key = KEYS[1]
local limit = tonumber(ARGV[1])
local ttl = tonumber(ARGV[2])

local count = redis.call('INCR', key)
if count == 1 then
    redis.call('EXPIRE', key, ttl)
end

if count > limit then
    redis.call('DECR', key)
    return 0
end
return 1
"""

LUA_RELEASE = """
local key = KEYS[1]
local count = redis.call('DECR', key)
if count <= 0 then
    redis.call('DEL', key)
    return 0
end
return count
"""


def acquire_fairness_slot(
    r: redis.Redis,
    org_id: str,
    kind: str = "pipeline",
    max_slots: int = DEFAULT_MAX_INFLIGHT,
    ttl: int = DEFAULT_SLOT_TTL,
) -> bool:
    """
    Atomically acquire a concurrency slot for an organization.
    Returns True if slot acquired, False if org is at capacity.
    """
    if not org_id:
        return True
    key = f"fair:{org_id}:{kind}"
    try:
        res = r.eval(LUA_ACQUIRE, 1, key, max_slots, ttl)
        return bool(res == 1)
    except Exception:
        # If Redis is unavailable or fails, allow execution rather than deadlocking
        return True


def release_fairness_slot(r: redis.Redis, org_id: str, kind: str = "pipeline") -> None:
    """Atomically release an organization's concurrency slot."""
    if not org_id:
        return
    key = f"fair:{org_id}:{kind}"
    try:
        r.eval(LUA_RELEASE, 1, key)
    except Exception:
        pass


@contextmanager
def fairness_slot(
    r: redis.Redis,
    org_id: str,
    kind: str = "pipeline",
    max_slots: int = DEFAULT_MAX_INFLIGHT,
    ttl: int = DEFAULT_SLOT_TTL,
):
    """
    Context manager for organization concurrency slots.
    Yields True if slot was acquired, False otherwise.
    Releases slot automatically on exit.
    """
    acquired = acquire_fairness_slot(r, org_id, kind, max_slots, ttl)
    try:
        yield acquired
    finally:
        if acquired and org_id:
            release_fairness_slot(r, org_id, kind)
