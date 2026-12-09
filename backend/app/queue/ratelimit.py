"""
Provider Rate Budgets (Spec 03 §8.2)
====================================

Token bucket rate limiter in Redis, atomic via Lua script.
Tracks external provider call rates per connection or platform:
rl:{platform}:{connection_id}
Delays the task when empty rather than failing it.
"""

import time
from typing import Tuple
import redis

LUA_TOKEN_BUCKET = """
local key = KEYS[1]
local rate = tonumber(ARGV[1])
local capacity = tonumber(ARGV[2])
local requested = tonumber(ARGV[3])
local now = tonumber(ARGV[4])

local data = redis.call('HMGET', key, 'tokens', 'last_updated')
local tokens = tonumber(data[1])
local last_updated = tonumber(data[2])

if not tokens then
    tokens = capacity
    last_updated = now
else
    local delta = math.max(0, now - last_updated)
    tokens = math.min(capacity, tokens + delta * rate)
    last_updated = now
end

if tokens >= requested then
    tokens = tokens - requested
    redis.call('HMSET', key, 'tokens', tokens, 'last_updated', last_updated)
    redis.call('EXPIRE', key, math.ceil(capacity / rate * 2 + 60))
    return {1, "0"}
else
    local missing = requested - tokens
    local wait_time = missing / rate
    redis.call('HMSET', key, 'tokens', tokens, 'last_updated', last_updated)
    redis.call('EXPIRE', key, math.ceil(capacity / rate * 2 + 60))
    return {0, tostring(wait_time)}
end
"""


def check_rate_budget(
    r: redis.Redis,
    platform: str,
    connection_id: str,
    rate: float = 1.0,
    capacity: int = 5,
    requested: int = 1,
) -> Tuple[bool, float]:
    """
    Check if a request is within the provider rate budget.
    Returns:
        (allowed: bool, wait_seconds: float)
        If allowed is True, wait_seconds is 0.0.
        If allowed is False, wait_seconds indicates how long until capacity is restored.
    """
    if not platform or not connection_id:
        return True, 0.0

    if not r:
        # Fail closed with retry delay when Redis rate budget store is offline
        return False, 60.0

    key = f"rl:{platform}:{connection_id}"
    now = time.time()
    try:
        res = r.eval(LUA_TOKEN_BUCKET, 1, key, rate, capacity, requested, now)
        allowed = bool(res[0] == 1)
        wait_sec = float(res[1]) if len(res) > 1 else 0.0
        return allowed, wait_sec
    except Exception:
        # Fall back to allowing request if Redis eval fails
        return True, 0.0
