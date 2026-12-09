"""
OAuth State Store (Spec 02 §8.1)
=================================

Stores single-use, 10-minute TTL OAuth state tokens with PKCE verifiers,
user_id, organization_id, and platform.

Uses Redis when available, falling back to an in-memory TTL store.
Atomic read-and-delete guarantees single-use.
"""

import os
import json
import time
from typing import Optional, Dict, Any
from app.broker.locks import get_redis_client

_in_memory_state: Dict[str, Dict[str, Any]] = {}


def save_oauth_state(state: str, payload: Dict[str, Any], ttl_seconds: int = 600) -> None:
    """Store state data with a strict TTL."""
    payload["created_at"] = time.time()
    payload["expires_at"] = time.time() + ttl_seconds
    
    client = get_redis_client()
    if client is not None:
        client.set(f"oauth:state:{state}", json.dumps(payload), ex=ttl_seconds)
    else:
        app_env = (os.getenv("APP_ENV") or "development").lower()
        if app_env == "production" or (os.getenv("OAUTH_STATE_FAIL_CLOSED") or "true").lower() == "true":
            raise RuntimeError("Redis unavailable; OAuth state persistence rejected (fail closed)")
        # Memory store with automatic cleanup of expired entries
        now = time.time()
        expired = [k for k, v in _in_memory_state.items() if v.get("expires_at", 0) < now]
        for k in expired:
            _in_memory_state.pop(k, None)
        _in_memory_state[state] = payload


def pop_oauth_state(state: str) -> Optional[Dict[str, Any]]:
    """
    Atomically retrieve and delete state.
    Returns None if missing or expired.
    """
    client = get_redis_client()
    if client is not None:
        # Atomic GET and DEL via Redis pipeline
        pipe = client.pipeline()
        pipe.get(f"oauth:state:{state}")
        pipe.delete(f"oauth:state:{state}")
        results = pipe.execute()
        val = results[0]
        if val:
            try:
                return json.loads(val)
            except Exception:
                return None
        return None
    else:
        payload = _in_memory_state.pop(state, None)
        if not payload:
            return None
        if payload.get("expires_at", 0) < time.time():
            return None
        return payload
