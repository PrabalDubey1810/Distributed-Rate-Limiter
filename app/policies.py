import json
import logging
import time
from typing import Dict, Literal, Optional
from pydantic import BaseModel, Field
from app.redis_client import get_redis
from redis.exceptions import RedisError

logger = logging.getLogger("rate_limiter")

# Valid algorithm choices
AlgorithmType = Literal["fixed_window", "sliding_window_log", "sliding_window_counter", "token_bucket"]

class RateLimitConfig(BaseModel):
    algorithm: AlgorithmType
    limit: int
    window: int  # in seconds

class TierPolicy(BaseModel):
    default: RateLimitConfig
    endpoints: Dict[str, RateLimitConfig] = Field(default_factory=dict)

# Default hardcoded fallback policies
DEFAULT_POLICIES: Dict[str, TierPolicy] = {
    "free": TierPolicy(
        default=RateLimitConfig(algorithm="fixed_window", limit=5, window=60),
        endpoints={
            "/api/resource": RateLimitConfig(algorithm="fixed_window", limit=3, window=60)
        }
    ),
    "paid": TierPolicy(
        default=RateLimitConfig(algorithm="token_bucket", limit=30, window=60),
        endpoints={
            "/api/resource": RateLimitConfig(algorithm="token_bucket", limit=60, window=60)
        }
    ),
    "admin": TierPolicy(
        default=RateLimitConfig(algorithm="sliding_window_log", limit=100, window=60),
        endpoints={
            "/api/resource": RateLimitConfig(algorithm="sliding_window_counter", limit=200, window=60)
        }
    )
}

# Local in-memory cache to prevent overloading Redis and ensure <5ms latency
# Maps tier -> (TierPolicy, last_fetched_timestamp)
_policy_cache: Dict[str, tuple[TierPolicy, float]] = {}
CACHE_TTL = 5.0  # Cache policy config for 5 seconds

async def get_policy(tier: str) -> TierPolicy:
    """
    Get the policy configuration for a given tier.
    Checks the in-memory cache first, then Redis.
    Falls back to the default hardcoded policy if not found in Redis.
    """
    now = time.time()
    if tier in _policy_cache:
        policy, timestamp = _policy_cache[tier]
        if now - timestamp < CACHE_TTL:
            return policy

    redis = get_redis()
    redis_key = f"rl:policy:{tier}"
    
    try:
        policy_json = await redis.get(redis_key)
        if policy_json:
            data = json.loads(policy_json)
            policy = TierPolicy(**data)
            _policy_cache[tier] = (policy, now)
            return policy
    except RedisError as e:
        logger.error(f"Failed to fetch policy for tier {tier} from Redis: {e}")
        # If fail-open/closed logic is handled elsewhere, we still need a fallback policy object here
    except Exception as e:
        logger.error(f"Error parsing policy for tier {tier}: {e}")

    # Fallback to default configuration
    policy = DEFAULT_POLICIES.get(tier, DEFAULT_POLICIES["free"])
    
    # Try to seed Redis with the default policy if we are connected and it wasn't there
    try:
        await redis.set(redis_key, policy.model_dump_json())
    except Exception:
        pass  # Ignore seeding errors during startup if Redis is down

    _policy_cache[tier] = (policy, now)
    return policy

async def set_policy(tier: str, policy: TierPolicy):
    """
    Update the policy configuration for a given tier in Redis,
    and invalidate the local cache.
    """
    redis = get_redis()
    redis_key = f"rl:policy:{tier}"
    await redis.set(redis_key, policy.model_dump_json())
    # Invalidate cache
    if tier in _policy_cache:
        del _policy_cache[tier]
    logger.info(f"Updated policy for tier {tier} in Redis and invalidated local cache.")
