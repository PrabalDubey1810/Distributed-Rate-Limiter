import logging
import json
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Depends
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import ValidationError

from app.redis_client import redis_manager, get_redis
from app.middleware import RateLimitMiddleware
from app.policies import get_policy, set_policy, TierPolicy
from app.dashboard import DASHBOARD_HTML

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("rate_limiter")

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: Initialize Redis Connection Pool
    logger.info("Starting up FastAPI and initializing Redis connection pool.")
    redis_manager.initialize()
    # Ping Redis to warm up the connection and check status
    alive = await redis_manager.is_alive()
    if alive:
        logger.info("Successfully connected to Redis.")
    else:
        logger.warning("Redis not reachable during startup. Using fail-open fallback configurations if configured.")
        
    yield
    
    # Shutdown: Close Redis Connection Pool
    logger.info("Shutting down FastAPI and closing Redis connection pool.")
    await redis_manager.close()

app = FastAPI(
    title="Distributed Rate Limiter Service",
    description="A multi-algorithm Redis-backed distributed rate limiter middleware with live analytics dashboard.",
    version="1.0.0",
    lifespan=lifespan
)

# Register the Rate Limiting Middleware
app.add_middleware(RateLimitMiddleware)

@app.get("/")
async def root():
    """Redirect root access to the analytics dashboard."""
    return RedirectResponse(url="/dashboard")

@app.get("/dashboard", response_class=HTMLResponse)
async def get_dashboard():
    """Expose the real-time dark-mode HTML analytics dashboard."""
    return HTMLResponse(content=DASHBOARD_HTML)

@app.get("/api/resource")
async def protected_resource():
    """
    A demo resource protected by the distributed rate limiter middleware.
    Accepts custom headers:
      - 'X-API-Key' / 'X-User-ID' (defines client identity)
      - 'X-Tier' (free, paid, admin) (defines rate limit policy)
    """
    return {"message": "Success! You have accessed the protected resource."}

@app.get("/api/policy/{tier}", response_model=TierPolicy)
async def get_policy_config(tier: str):
    """Retrieve the rate limit policy configuration for a given tier."""
    if tier not in ["free", "paid", "admin"]:
        raise HTTPException(status_code=404, detail="Policy tier not found.")
    return await get_policy(tier)

@app.post("/admin/policy/{tier}")
async def update_policy_config(tier: str, policy: TierPolicy):
    """
    Dynamically update the policy config for a given tier.
    Propagates changes immediately across all instances via shared Redis.
    """
    if tier not in ["free", "paid", "admin"]:
        raise HTTPException(status_code=400, detail="Invalid policy tier.")
    try:
        await set_policy(tier, policy)
        return {"message": f"Successfully updated rate limit policy for tier: {tier}."}
    except Exception as e:
        logger.exception("Failed to update policy")
        raise HTTPException(status_code=500, detail=f"Failed to update policy: {str(e)}")

@app.get("/metrics")
async def get_metrics():
    """
    Exposes Redis-backed request metrics, client counts, and rolling activity logs
    consumed by the live monitoring dashboard.
    """
    redis = get_redis()
    try:
        total = int(await redis.get("rl:metrics:total_requests") or 0)
        allowed = int(await redis.get("rl:metrics:allowed_requests") or 0)
        blocked = int(await redis.get("rl:metrics:blocked_requests") or 0)
        
        clients_set = await redis.smembers("rl:metrics:clients")
        clients = []
        for client_id in clients_set:
            client_data = await redis.hgetall(f"rl:metrics:client:{client_id}")
            if client_data:
                clients.append({
                    "id": client_data.get("id", client_id),
                    "tier": client_data.get("tier", "unknown"),
                    "last_seen": float(client_data.get("last_seen", 0)),
                    "allowed": int(client_data.get("allowed", 0)),
                    "blocked": int(client_data.get("blocked", 0))
                })
        
        # Sort clients by last seen (most recent first)
        clients.sort(key=lambda x: x["last_seen"], reverse=True)

        # Retrieve the last 50 activity log entries
        activity_json = await redis.lrange("rl:metrics:activity", 0, -1)
        activity = [json.loads(a) for a in activity_json]
        
        # Load active policy definitions for dashboard display
        policies = {}
        for tier in ["free", "paid", "admin"]:
            try:
                policies[tier] = (await get_policy(tier)).model_dump()
            except Exception:
                pass

        return {
            "total_requests": total,
            "allowed_requests": allowed,
            "blocked_requests": blocked,
            "clients": clients,
            "activity": activity,
            "policies": policies
        }
    except Exception as e:
        logger.error(f"Error fetching rate-limiter metrics: {e}")
        return {
            "total_requests": 0,
            "allowed_requests": 0,
            "blocked_requests": 0,
            "clients": [],
            "activity": [],
            "policies": {},
            "error": str(e)
        }

@app.post("/admin/metrics/reset")
async def reset_metrics():
    """Helper admin route to reset metrics counters for clean testing."""
    redis = get_redis()
    try:
        keys_to_del = [
            "rl:metrics:total_requests",
            "rl:metrics:allowed_requests",
            "rl:metrics:blocked_requests",
            "rl:metrics:clients",
            "rl:metrics:activity"
        ]
        # Find and delete client metrics hashes
        clients = await redis.smembers("rl:metrics:clients")
        for client in clients:
            keys_to_del.append(f"rl:metrics:client:{client}")
            
        await redis.delete(*keys_to_del)
        return {"message": "Metrics reset successfully."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to reset metrics: {e}")
