import time
import json
import logging
from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from redis.exceptions import RedisError

from app.redis_client import get_redis, FAIL_OPEN
from app.policies import get_policy
from app.limiters.fixed_window import FixedWindowLimiter
from app.limiters.sliding_window_log import SlidingWindowLogLimiter
from app.limiters.sliding_window_counter import SlidingWindowCounterLimiter
from app.limiters.token_bucket import TokenBucketLimiter

logger = logging.getLogger("rate_limiter")

def resolve_client_tier(request: Request) -> str:
    # 1. Check explicit X-Tier header (useful for testing/demo)
    tier = request.headers.get("x-tier")
    if tier in ["free", "paid", "admin"]:
        return tier
    
    # 2. Check API key prefix or content
    api_key = request.headers.get("x-api-key")
    if api_key:
        api_key = api_key.lower()
        if "admin" in api_key:
            return "admin"
        elif "paid" in api_key:
            return "paid"
        
    # 3. Check User ID prefix or content
    user_id = request.headers.get("x-user-id")
    if user_id:
        user_id = user_id.lower()
        if "admin" in user_id:
            return "admin"
        elif "paid" in user_id:
            return "paid"
            
    return "free"

def resolve_client_id(request: Request) -> str:
    # Identify client by: 1. API key, 2. User ID, 3. IP
    api_key = request.headers.get("x-api-key")
    if api_key:
        return f"key:{api_key}"
    
    user_id = request.headers.get("x-user-id")
    if user_id:
        return f"user:{user_id}"
        
    # Fallback to IP address
    client_ip = request.client.host if request.client else "unknown"
    return f"ip:{client_ip}"

class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app):
        super().__init__(app)
        # Initialize limiters
        redis_client = get_redis()
        self.limiters = {
            "fixed_window": FixedWindowLimiter(redis_client),
            "sliding_window_log": SlidingWindowLogLimiter(redis_client),
            "sliding_window_counter": SlidingWindowCounterLimiter(redis_client),
            "token_bucket": TokenBucketLimiter(redis_client),
        }

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        path = request.url.path
        
        # Bypass rate limiting for metrics, policy, and dashboard endpoints to prevent infinite loops
        if path.startswith("/metrics") or path.startswith("/dashboard") or path.startswith("/api/policy") or path.startswith("/admin/policy") or path.startswith("/static"):
            return await call_next(request)

        client_id = resolve_client_id(request)
        tier = resolve_client_tier(request)
        
        try:
            # 1. Fetch policy for client's tier
            policy = await get_policy(tier)
            
            # 2. Get specific endpoint config or default
            config = policy.endpoints.get(path, policy.default)
            
            # 3. Get corresponding limiter
            limiter = self.limiters.get(config.algorithm)
            if not limiter:
                logger.error(f"Unknown algorithm {config.algorithm}, defaulting to fixed_window")
                limiter = self.limiters["fixed_window"]
                
            # 4. Check rate limit
            res = await limiter.is_allowed(client_id, path, config.limit, config.window)
            
            # 5. Record telemetry in Redis asynchronously (don't block request)
            await self._record_telemetry(client_id, path, tier, config.algorithm, res.allowed)

            if res.allowed:
                response = await call_next(request)
                response.headers["X-RateLimit-Limit"] = str(res.limit)
                response.headers["X-RateLimit-Remaining"] = str(res.remaining)
                response.headers["X-RateLimit-Reset"] = str(res.reset)
                return response
            else:
                response = JSONResponse(
                    status_code=429,
                    content={
                        "detail": f"Rate limit exceeded. Try again in {res.retry_after} seconds.",
                        "retry_after": res.retry_after
                    }
                )
                response.headers["X-RateLimit-Limit"] = str(res.limit)
                response.headers["X-RateLimit-Remaining"] = "0"
                response.headers["X-RateLimit-Reset"] = str(res.reset)
                response.headers["Retry-After"] = str(res.retry_after)
                return response

        except (RedisError, ConnectionError) as e:
            logger.error(f"Redis connection failure in rate limiter: {e}")
            if FAIL_OPEN:
                logger.warning("Redis is unavailable. Fail-open mode active: allowing request.")
                response = await call_next(request)
                response.headers["X-RateLimit-Limit"] = "-1"
                response.headers["X-RateLimit-Remaining"] = "-1"
                response.headers["X-RateLimit-Reset"] = "0"
                return response
            else:
                logger.error("Redis is unavailable. Fail-closed mode active: blocking request.")
                return JSONResponse(
                    status_code=503,
                    content={"detail": "Rate limiting service temporarily unavailable."}
                )
        except Exception as e:
            logger.exception(f"Unexpected error in rate limiter: {e}")
            # In case of any unexpected internal error, we default to fail-open
            return await call_next(request)

    async def _record_telemetry(self, client_id: str, path: str, tier: str, algorithm: str, allowed: bool):
        try:
            redis = get_redis()
            pipe = redis.pipeline()
            
            # Global counters
            pipe.incr("rl:metrics:total_requests")
            if allowed:
                pipe.incr("rl:metrics:allowed_requests")
                pipe.hincrby(f"rl:metrics:client:{client_id}", "allowed", 1)
            else:
                pipe.incr("rl:metrics:blocked_requests")
                pipe.hincrby(f"rl:metrics:client:{client_id}", "blocked", 1)
                
            # Log client info
            pipe.hset(f"rl:metrics:client:{client_id}", mapping={
                "tier": tier,
                "last_seen": str(time.time()),
                "id": client_id
            })
            
            # Store in set of active clients
            pipe.sadd("rl:metrics:clients", client_id)

            # Record activity log
            activity = {
                "client_id": client_id,
                "path": path,
                "tier": tier,
                "algorithm": algorithm,
                "allowed": allowed,
                "timestamp": time.time()
            }
            pipe.lpush("rl:metrics:activity", json.dumps(activity))
            pipe.ltrim("rl:metrics:activity", 0, 49) # keep last 50 requests
            
            await pipe.execute()
        except Exception as e:
            # Silently log telemetry errors to avoid interrupting API flow
            logger.debug(f"Failed to record rate limit telemetry: {e}")
