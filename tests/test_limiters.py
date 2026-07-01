import os
import asyncio
import pytest
import pytest_asyncio
from redis.asyncio import Redis

# Set Redis test environment variable
os.environ["REDIS_URL"] = os.getenv("REDIS_URL", "redis://localhost:6379/0")

from app.redis_client import redis_manager
from app.limiters.fixed_window import FixedWindowLimiter
from app.limiters.sliding_window_log import SlidingWindowLogLimiter
from app.limiters.sliding_window_counter import SlidingWindowCounterLimiter
from app.limiters.token_bucket import TokenBucketLimiter

@pytest_asyncio.fixture(scope="module")
async def redis_client():
    redis_manager.initialize()
    client = redis_manager.get_client()
    # Ensure Redis is running
    try:
        await client.ping()
    except Exception as e:
        pytest.skip(f"Redis is not running, skipping integration tests: {e}")
    yield client
    await redis_manager.close()

@pytest_asyncio.fixture(autouse=True)
async def clean_redis(redis_client: Redis):
    # Clean up rate limiter keys before every test
    keys = await redis_client.keys("rl:*")
    if keys:
        await redis_client.delete(*keys)
    yield

@pytest.mark.asyncio
async def test_fixed_window_limiter(redis_client: Redis):
    limiter = FixedWindowLimiter(redis_client)
    client_id = "test_fixed"
    endpoint = "/api/test"
    limit = 3
    window = 2  # 2 second window

    # 1. Allow 3 requests
    for i in range(3):
        res = await limiter.is_allowed(client_id, endpoint, limit, window)
        assert res.allowed is True
        assert res.remaining == limit - (i + 1)
        assert res.retry_after == 0

    # 2. 4th request must be blocked
    res = await limiter.is_allowed(client_id, endpoint, limit, window)
    assert res.allowed is False
    assert res.remaining == 0
    assert res.retry_after > 0

    # 3. Sleep until window expires, then allow again
    await asyncio.sleep(res.retry_after + 0.1)
    res = await limiter.is_allowed(client_id, endpoint, limit, window)
    assert res.allowed is True
    assert res.remaining == limit - 1

@pytest.mark.asyncio
async def test_sliding_window_log_limiter(redis_client: Redis):
    limiter = SlidingWindowLogLimiter(redis_client)
    client_id = "test_sliding_log"
    endpoint = "/api/test"
    limit = 3
    window = 2  # 2 seconds sliding window

    # Send requests at t=0, t=0.5, t=1.0
    res = await limiter.is_allowed(client_id, endpoint, limit, window)
    assert res.allowed is True
    assert res.remaining == 2
    
    await asyncio.sleep(0.5)
    res = await limiter.is_allowed(client_id, endpoint, limit, window)
    assert res.allowed is True
    assert res.remaining == 1
    
    await asyncio.sleep(0.5)
    res = await limiter.is_allowed(client_id, endpoint, limit, window)
    assert res.allowed is True
    assert res.remaining == 0

    # 4th request immediately must be blocked
    res = await limiter.is_allowed(client_id, endpoint, limit, window)
    assert res.allowed is False
    assert res.retry_after > 0

    # Sleep 1.1 seconds: request at t=0 has slid out of the 2-second window
    # Therefore, 1 slot opens up.
    await asyncio.sleep(1.1)
    res = await limiter.is_allowed(client_id, endpoint, limit, window)
    assert res.allowed is True
    assert res.remaining == 0  # Still 2 active requests inside the window (from t=0.5 and t=1.0)

@pytest.mark.asyncio
async def test_sliding_window_counter_limiter(redis_client: Redis):
    limiter = SlidingWindowCounterLimiter(redis_client)
    client_id = "test_sliding_counter"
    endpoint = "/api/test"
    limit = 5
    window = 2

    # Allow first 5 requests
    for i in range(5):
        res = await limiter.is_allowed(client_id, endpoint, limit, window)
        assert res.allowed is True

    # 6th request must be blocked
    res = await limiter.is_allowed(client_id, endpoint, limit, window)
    assert res.allowed is False
    assert res.retry_after > 0

@pytest.mark.asyncio
async def test_token_bucket_limiter(redis_client: Redis):
    limiter = TokenBucketLimiter(redis_client)
    client_id = "test_token_bucket"
    endpoint = "/api/test"
    limit = 5      # Max capacity = 5 tokens
    window = 5     # Refill rate = 5 tokens / 5s = 1 token/sec

    # Consume all 5 tokens
    for i in range(5):
        res = await limiter.is_allowed(client_id, endpoint, limit, window)
        assert res.allowed is True
        assert res.remaining == limit - (i + 1)

    # 6th request should fail
    res = await limiter.is_allowed(client_id, endpoint, limit, window)
    assert res.allowed is False
    assert res.retry_after >= 1

    # Sleep 1.1s to allow 1 token to refill
    await asyncio.sleep(1.1)
    res = await limiter.is_allowed(client_id, endpoint, limit, window)
    assert res.allowed is True
    assert res.remaining == 0

    # Next request immediately fails
    res = await limiter.is_allowed(client_id, endpoint, limit, window)
    assert res.allowed is False
