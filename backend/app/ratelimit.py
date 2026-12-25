"""
Abuse Protection & Rate Limiting (Spec 05 §7.1)
==============================================

Redis-backed sliding window rate limiter with HTTP 429 and Retry-After headers.
Falls back to memory dictionary if Redis is unavailable.
"""

import time
import os
from typing import Dict, Any, Optional
from fastapi import Request, HTTPException, status
from app.database import get_redis_client

# Policy definition: (max_requests, window_seconds)
RATE_LIMIT_POLICIES = {
    "login": (10, 60),            # 10 / min
    "demo_session": (10, 60),     # 10 / min
    "signup_status": (30, 60),    # 30 / min
    "execute_draft": (30, 60),    # 30 / min
    "upload": (20, 60),           # 20 / min
    "admin": (60, 60),            # 60 / min
    "default": (120, 60),         # 120 / min
}

_MEMORY_BUCKETS: Dict[str, list] = {}


def check_rate_limit(key: str, policy_name: str = "default"):
    """
    Checks rate limit using sliding window.
    Raises HTTPException(429) if exceeded with Retry-After header.
    """
    max_reqs, window_sec = RATE_LIMIT_POLICIES.get(policy_name, RATE_LIMIT_POLICIES["default"])
    now = time.time()
    r = get_redis_client()

    if not r:
        app_env = (os.getenv("APP_ENV") or "development").lower()
        if app_env == "production" or (os.getenv("SECURITY_RATELIMIT_FAIL_CLOSED") or "true").lower() == "true":
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Security rate limiter unavailable; please retry shortly",
                headers={"Retry-After": "5"}
            )

    if r:
        redis_key = f"ratelimit:{policy_name}:{key}"
        try:
            pipe = r.pipeline()
            pipe.zremrangebyscore(redis_key, 0, now - window_sec)
            pipe.zadd(redis_key, {str(now): now})
            pipe.zcard(redis_key)
            pipe.expire(redis_key, window_sec)
            res = pipe.execute()

            current_count = res[2]
            if current_count > max_reqs:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"Rate limit exceeded for policy '{policy_name}'. Please wait before retrying.",
                    headers={"Retry-After": str(window_sec)}
                )
            return
        except HTTPException:
            raise
        except Exception:
            pass  # Fallback to memory below

    # In-memory sliding window fallback
    bucket = _MEMORY_BUCKETS.setdefault(f"{policy_name}:{key}", [])
    cutoff = now - window_sec
    _MEMORY_BUCKETS[f"{policy_name}:{key}"] = [t for t in bucket if t > cutoff]

    if len(_MEMORY_BUCKETS[f"{policy_name}:{key}"]) >= max_reqs:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded for policy '{policy_name}'.",
            headers={"Retry-After": str(window_sec)}
        )

    _MEMORY_BUCKETS[f"{policy_name}:{key}"].append(now)
