import time
import math
from app.limiters.base import BaseRateLimiter, RateLimitResult

LUA_SCRIPT = """
local current_key = KEYS[1]
local previous_key = KEYS[2]
local limit = tonumber(ARGV[1])
local window_size = tonumber(ARGV[2])
local now = tonumber(ARGV[3])
local current_window_start = tonumber(ARGV[4])

local current_count = tonumber(redis.call('get', current_key) or 0)
local previous_count = tonumber(redis.call('get', previous_key) or 0)

local time_passed_in_current_window = now - current_window_start
local weight = time_passed_in_current_window / window_size

local estimated_count = previous_count * (1 - weight) + current_count

if estimated_count < limit then
    local next_val = redis.call('incr', current_key)
    if tonumber(next_val) == 1 then
        redis.call('expire', current_key, math.ceil(window_size * 2 + 5))
    end
    local remaining = math.max(0, math.floor(limit - (estimated_count + 1)))
    local time_to_reset = math.ceil(window_size - time_passed_in_current_window)
    return {1, remaining, time_to_reset}
else
    local time_to_reset = 0
    if previous_count > 0 then
        local needed_weight = 1 - ((limit - current_count) / previous_count)
        local needed_time_passed = needed_weight * window_size
        time_to_reset = math.ceil(needed_time_passed - time_passed_in_current_window)
    else
        time_to_reset = math.ceil(window_size - time_passed_in_current_window)
    end
    time_to_reset = math.min(math.max(1, time_to_reset), window_size)
    return {0, 0, time_to_reset}
end
"""

class SlidingWindowCounterLimiter(BaseRateLimiter):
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
        current_window_start = math.floor(now / window) * window
        previous_window_start = current_window_start - window
        
        current_key = f"rl:sliding_counter:{client_id}:{endpoint}:{current_window_start}"
        previous_key = f"rl:sliding_counter:{client_id}:{endpoint}:{previous_window_start}"
        
        allowed_flag, remaining, ttl = await self._script(
            keys=[current_key, previous_key], 
            args=[limit, window, now, current_window_start]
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
