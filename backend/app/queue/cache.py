"""
Redis Cache Helper & Calendar Free/Busy Cache (Spec 03 §8.3)
============================================================

Provides typed Redis caching with:
- Mandatory TTL on all cached keys
- 64 KB value size ceiling
- JSON-only serialization
- Namespace prefix 'cache:'
- Scoped calendar free/busy cache with cross-connection isolation
- Instant invalidation on event creation
"""

import json
from typing import Any, Optional
import redis

PREFIX = "cache:"
MAX_VALUE_BYTES = 64 * 1024  # 64 KB ceiling


def cache_get(r: redis.Redis, key: str) -> Optional[Any]:
    """Retrieve and deserialize JSON value from Redis cache."""
    if r is None:
        return None
    try:
        full_key = f"{PREFIX}{key}"
        val = r.get(full_key)
        if val is None:
            return None
        return json.loads(val)
    except Exception:
        return None


def cache_set(r: redis.Redis, key: str, value: Any, ttl: int, max_bytes: int = MAX_VALUE_BYTES) -> bool:
    """
    Store JSON value in Redis cache with mandatory TTL.
    Fails if serialized payload exceeds max_bytes or ttl <= 0.
    """
    if r is None:
        return False
    if ttl <= 0:
        raise ValueError("Cache TTL is mandatory and must be > 0")

    try:
        serialized = json.dumps(value)
        if len(serialized.encode("utf-8")) > max_bytes:
            return False

        full_key = f"{PREFIX}{key}"
        return bool(r.set(full_key, serialized, ex=ttl))
    except Exception:
        return False


def cache_delete(r: redis.Redis, key: str) -> bool:
    """Delete a key from Redis cache."""
    if r is None:
        return False
    try:
        full_key = f"{PREFIX}{key}"
        return bool(r.delete(full_key))
    except Exception:
        return False


def get_calendar_freebusy(r: redis.Redis, connection_id: str, window_hash: str) -> Optional[Any]:
    """Retrieve cached calendar free/busy slots strictly scoped by connection_id."""
    if not connection_id or not window_hash:
        return None
    return cache_get(r, f"cal_freebusy:{connection_id}:{window_hash}")


def set_calendar_freebusy(
    r: redis.Redis,
    connection_id: str,
    window_hash: str,
    result: Any,
    ttl: int = 45,
) -> bool:
    """Store calendar free/busy slots for up to 45 seconds."""
    if not connection_id or not window_hash:
        return False
    return cache_set(r, f"cal_freebusy:{connection_id}:{window_hash}", result, ttl=ttl)


def invalidate_calendar_cache(r: redis.Redis, connection_id: str) -> int:
    """
    Invalidate all cached free/busy windows for a specific connection.
    Called immediately upon creating an event to prevent double booking.
    """
    if r is None or not connection_id:
        return 0
    try:
        pattern = f"{PREFIX}cal_freebusy:{connection_id}:*"
        keys = r.keys(pattern)
        if keys:
            return r.delete(*keys)
    except Exception:
        return 0
    return 0
