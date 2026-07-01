import time
from app.limiters.base import BaseRateLimiter, RateLimitResult

LUA_SCRIPT = """
local key = KEYS[1]
local max_tokens = tonumber(ARGV[1])
local refill_rate = tonumber(ARGV[2])
local now = tonumber(ARGV[3])
local requested = tonumber(ARGV[4] or 1)

local data = redis.call('hmget', key, 'tokens', 'last_updated')
local tokens = tonumber(data[1])
local last_updated = tonumber(data[2])

if not tokens then
    tokens = max_tokens
    last_updated = now
else
    local elapsed = math.max(0, now - last_updated)
    tokens = math.min(max_tokens, tokens + elapsed * refill_rate)
end

if tokens >= requested then
    tokens = tokens - requested
    last_updated = now
    redis.call('hmset', key, 'tokens', tokens, 'last_updated', last_updated)
    redis.call('expire', key, math.ceil(max_tokens / refill_rate) + 10)
    
    local remaining = math.floor(tokens)
    local time_to_reset = math.ceil((max_tokens - tokens) / refill_rate)
    return {1, remaining, time_to_reset}
else
    local remaining = math.floor(tokens)
    local time_to_reset = math.ceil((requested - tokens) / refill_rate)
    return {0, remaining, time_to_reset}
end
"""

class TokenBucketLimiter(BaseRateLimiter):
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
        # Max capacity is the limit, and refill rate is limit / window (tokens per second)
        max_tokens = limit
        refill_rate = limit / window
        key = f"rl:token_bucket:{client_id}:{endpoint}"
        
        allowed_flag, remaining, ttl = await self._script(
            keys=[key], 
            args=[max_tokens, refill_rate, now, 1]
        )
        
        is_allowed = allowed_flag == 1
        reset_time = int(now) + max(0, ttl)
        retry_after = max(0, ttl) if not is_allowed else 0
        
        return RateLimitResult(
            allowed=is_allowed,
            limit=limit,
            remaining=remaining,
            reset=reset_time,
            retry_after=retry_after
        )
