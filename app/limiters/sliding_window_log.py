import time
import uuid
from app.limiters.base import BaseRateLimiter, RateLimitResult

LUA_SCRIPT = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local window_ms = tonumber(ARGV[2])
local limit = tonumber(ARGV[3])
local val = ARGV[4]

local clear_before = now - window_ms
redis.call('zremrangebyscore', key, '-inf', clear_before)

local count = redis.call('zcard', key)
if count < limit then
    redis.call('zadd', key, now, val)
    redis.call('expire', key, math.ceil(window_ms / 1000) + 1)
    
    local remaining = limit - (count + 1)
    local oldest = redis.call('zrange', key, 0, 0, 'withscores')
    local ttl = math.ceil(window_ms / 1000)
    if #oldest > 0 then
        local oldest_score = tonumber(oldest[2])
        ttl = math.max(0, math.ceil(((oldest_score + window_ms) - now) / 1000))
    end
    return {1, remaining, ttl}
else
    local oldest = redis.call('zrange', key, 0, 0, 'withscores')
    local ttl = math.ceil(window_ms / 1000)
    if #oldest > 0 then
        local oldest_score = tonumber(oldest[2])
        ttl = math.max(0, math.ceil(((oldest_score + window_ms) - now) / 1000))
    end
    return {0, 0, ttl}
end
"""

class SlidingWindowLogLimiter(BaseRateLimiter):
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
        now_ms = int(time.time() * 1000)
        window_ms = window * 1000
        val = f"{now_ms}:{uuid.uuid4().hex}"
        key = f"rl:sliding_log:{client_id}:{endpoint}"
        
        allowed_flag, remaining, ttl = await self._script(
            keys=[key], 
            args=[now_ms, window_ms, limit, val]
        )
        
        is_allowed = allowed_flag == 1
        reset_time = int(time.time()) + max(0, ttl)
        retry_after = max(0, ttl) if not is_allowed else 0
        
        return RateLimitResult(
            allowed=is_allowed,
            limit=limit,
            remaining=remaining,
            reset=reset_time,
            retry_after=retry_after
        )
