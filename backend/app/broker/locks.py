"""
Locking helper for token refresh and scheduled tasks (Spec 02 §9.2, §12.1)
==========================================================================

Uses Redis distributed locks when Redis is online.
Falls back to asyncio in-process mutexes for local development and test runners.
"""

import os
import time
import asyncio
from contextlib import asynccontextmanager
from typing import Dict

_redis_client = None
_redis_checked = False
_in_memory_locks: Dict[str, asyncio.Lock] = {}


def reset_redis_client():
    global _redis_client, _redis_checked
    _redis_client = None
    _redis_checked = False


def get_redis_client():
    global _redis_client, _redis_checked
    if _redis_checked:
        return _redis_client
    _redis_checked = True
    try:
        import redis
        url = (os.getenv("REDIS_URL") or "redis://localhost:6379/0")
        client = redis.from_url(url, decode_responses=True, socket_connect_timeout=0.2)
        client.ping()
        _redis_client = client
        return _redis_client
    except Exception:
        _redis_client = None
        return None


class BrokerBusy(Exception):
    """Raised when lock cannot be acquired within wait timeout."""
    pass


@asynccontextmanager
async def connection_lock(key: str, ttl: int = 30, wait: int = 15):
    """
    Acquire a mutex lock for the given key.
    Raises BrokerBusy if not acquired within wait seconds.
    """
    client = get_redis_client()
    if client is not None:
        lock = client.lock(name=key, timeout=ttl)
        start = time.monotonic()
        acquired = False
        while not acquired:
            acquired = lock.acquire(blocking=False)
            if acquired:
                break
            if time.monotonic() - start >= wait:
                raise BrokerBusy(f"Failed to acquire lock for {key} within {wait}s")
            await asyncio.sleep(0.05)
        try:
            yield
        finally:
            try:
                lock.release()
            except Exception:
                pass
    else:
        app_env = (os.getenv("APP_ENV") or "development").lower()
        if app_env == "production":
            raise BrokerBusy(
                f"Redis unavailable and APP_ENV is production; in-process lock fallback is strictly prohibited for '{key}'"
            )
        allow_fallback = (os.getenv("ALLOW_INPROCESS_LOCK_FALLBACK") or "false").lower() in ("true", "1", "yes")
        if not allow_fallback:
            raise BrokerBusy(
                f"Redis unavailable and ALLOW_INPROCESS_LOCK_FALLBACK is false; cannot safely lock '{key}'"
            )
        # In-process asyncio lock (opt-in for single-process testing/dev)
        if key not in _in_memory_locks:
            _in_memory_locks[key] = asyncio.Lock()
        lock = _in_memory_locks[key]
        try:
            await asyncio.wait_for(lock.acquire(), timeout=wait)
        except asyncio.TimeoutError:
            raise BrokerBusy(f"In-process lock timeout for {key}")
        try:
            yield
        finally:
            lock.release()
