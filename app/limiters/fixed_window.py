import time
import math
from app.limiters.base import BaseRateLimiter, RateLimitResult

LUA_SCRIPT = """
local key = KEYS[1]
local limit = tonumber(ARGV[1])
local window = tonumber(ARGV[2])

local current = redis.call('get', key)
if current and tonumber(current) >= limit then
    local ttl = redis.call('ttl', key)
    if ttl < 0 then
        redis.call('expire', key, window)
        ttl = window
    end
    return {0, tonumber(current), ttl}
else
    local next_val = redis.call('incr', key)
    if tonumber(next_val) == 1 then
        redis.call('expire', key, window)
    end
    local ttl = redis.call('ttl', key)
    if ttl < 0 then
        redis.call('expire', key, window)
        ttl = window
    end
    return {1, tonumber(next_val), ttl}
end
"""

class FixedWindowLimiter(BaseRateLimiter):
    def __init__(self, redis_client):
        super().__init__(redis_client)
        self._script = self.redis.register_script(LUA_SCRIPT)

    async def is_allowed(
        self, 
        client_id: str, 
        endpoint: str, 
        limit: int, 
        window: int, 
        **kwargs
    ) -> RateLimitResult:
        now = time.time()
        # Find start of current window
        window_id = math.floor(now / window)
        key = f"rl:fixed:{client_id}:{endpoint}:{window_id}"
        
        # Run atomic script
        # keys=[key], args=[limit, window]
        allowed_flag, current_count, ttl = await self._script(
            keys=[key], 
            args=[limit, window]
        )
        
        is_allowed = allowed_flag == 1
        reset_time = int(now) + max(0, ttl)
        
        remaining = max(0, limit - current_count) if is_allowed else 0
        retry_after = max(0, ttl) if not is_allowed else 0
        
        return RateLimitResult(
            allowed=is_allowed,
            limit=limit,
            remaining=remaining,
            reset=reset_time,
            retry_after=retry_after
        )
