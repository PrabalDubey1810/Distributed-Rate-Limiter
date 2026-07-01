import os
import logging
from typing import Optional
from redis.asyncio import Redis, ConnectionPool
from redis.exceptions import RedisError

logger = logging.getLogger("rate_limiter")

# Configurations
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
FAIL_OPEN = os.getenv("FAIL_OPEN", "true").lower() == "true"

class RedisClientManager:
    def __init__(self):
        self.pool: Optional[ConnectionPool] = None
        self._redis: Optional[Redis] = None

    def initialize(self):
        if not self.pool:
            logger.info(f"Initializing Redis connection pool to {REDIS_URL}")
            self.pool = ConnectionPool.from_url(
                REDIS_URL, 
                decode_responses=True,
                socket_timeout=2.0,
                socket_connect_timeout=2.0,
                retry_on_timeout=True
            )
            self._redis = Redis(connection_pool=self.pool)

    def get_client(self) -> Redis:
        if not self._redis:
            self.initialize()
        return self._redis

    async def is_alive(self) -> bool:
        client = self.get_client()
        try:
            await client.ping()
            return True
        except RedisError as e:
            logger.error(f"Redis is unavailable: {e}")
            return False

    async def close(self):
        if self._redis:
            await self._redis.aclose()
        if self.pool:
            await self.pool.disconnect()
            self.pool = None
            self._redis = None

redis_manager = RedisClientManager()

def get_redis() -> Redis:
    return redis_manager.get_client()
