import time
from abc import ABC, abstractmethod
from pydantic import BaseModel
from redis.asyncio import Redis

class RateLimitResult(BaseModel):
    allowed: bool
    limit: int
    remaining: int
    reset: int        # Unix epoch timestamp when limit resets
    retry_after: int  # Seconds to wait until next slot (0 if allowed)

class BaseRateLimiter(ABC):
    def __init__(self, redis_client: Redis):
        self.redis = redis_client

    @abstractmethod
    async def is_allowed(
        self, 
        client_id: str, 
        endpoint: str, 
        limit: int, 
        window: int, 
        **kwargs
    ) -> RateLimitResult:
        """
        Check if the request is allowed for the given client_id and endpoint.
        
        Args:
            client_id: Unique identifier for the client (IP, API Key, User ID)
            endpoint: The API endpoint being accessed
            limit: The maximum number of requests allowed
            window: The window size in seconds
            **kwargs: Extra parameters (e.g., refill_rate for token bucket)
            
        Returns:
            RateLimitResult object
        """
        pass
