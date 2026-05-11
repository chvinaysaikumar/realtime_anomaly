"""
Rate Limiting Middleware (Asyncio-Compatible)
Prevents API abuse by limiting request rates using Redis or in-memory fallback
"""

from fastapi import Request, HTTPException, status
from starlette.middleware.base import BaseHTTPMiddleware
import time
import asyncio # Import asyncio
from collections import defaultdict
from typing import Optional # Import Optional

from config.config import get_config_instance
from src.utilities.logging_setup import get_logger
# --- UPDATE 1: Import AsyncRedisManager for type hint (optional but good practice) ---
from src.state.redis_manager import AsyncRedisManager # <-- Use async type hint
# --- End UPDATE 1 ---

logger = get_logger(__name__)


class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    Rate limiting middleware using Redis (asyncio-compatible)
    Implements sliding window rate limiting
    """

    def __init__(self, app, config=None):
        super().__init__(app)
        self.config = config or get_config_instance()
        # --- UPDATE 2: Remove Redis manager from init ---
        # self.redis_manager = None # Removed
        # --- End UPDATE 2 ---
        # In-memory store is still okay to initialize here
        self.memory_store = defaultdict(list)
        logger.info("RateLimitMiddleware initialized.")
        # Check if Redis is intended but maybe log warning later if not found in state
        # if not hasattr(self.config.redis, 'host'):
        #     logger.warning("Redis config missing, rate limiting will use in-memory store only.")

    async def dispatch(self, request: Request, call_next):
        """Process request and enforce rate limits asynchronously"""

        # Get client identifier (IP address)
        client_ip = request.client.host if request.client else "unknown"

        # --- UPDATE 3: Access Redis manager from app state ---
        redis_manager: Optional[AsyncRedisManager] = getattr(request.app.state, 'redis_manager', None)
        # --- End UPDATE 3 ---

        # Check rate limit (pass manager instance)
        # --- UPDATE 4: Await the async check ---
        limit_ok = await self._check_rate_limit(client_ip, redis_manager)
        # --- End UPDATE 4 ---

        if not limit_ok:
            logger.warning(f"Rate limit exceeded for {client_ip}")
            # Use configurable retry-after if available, else default
            retry_after = str(getattr(self.config.redis, 'rate_limit_ttl', 60))
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Please try again later.",
                headers={"Retry-After": retry_after}
            )

        response = await call_next(request)
        return response

    # --- UPDATE 5: Make check async, accept manager ---
    async def _check_rate_limit(self, client_id: str, redis_manager: Optional[AsyncRedisManager]) -> bool:
        # --- End UPDATE 5 ---
        """
        Check if client has exceeded rate limit asynchronously

        Args:
            client_id: Client identifier (usually IP address)
            redis_manager: The AsyncRedisManager instance (or None)

        Returns:
            True if within rate limit, False otherwise
        """
        current_time = time.time()
        # Use config values directly
        window_size = self.config.redis.rate_limit_ttl
        max_requests = self.config.security.rate_limit_per_minute

        # --- UPDATE 6: Prioritize Redis check ---
        if redis_manager and redis_manager.client: # Check if manager exists and client is initialized
            # Await the async Redis check
            return await self._check_rate_limit_redis(
                redis_manager, client_id, current_time, window_size, max_requests
            )
        else:
            # Fallback to sync memory check (usually fast enough)
            if redis_manager is None:
                logger.warning("Redis manager not found in app state, using in-memory rate limiting.", once=True) # Log only once
            return self._check_rate_limit_memory(
                client_id, current_time, window_size, max_requests
            )
        # --- End UPDATE 6 ---

    # --- UPDATE 7: Make Redis check async, use await ---
    async def _check_rate_limit_redis(
            self,
            redis_manager: AsyncRedisManager, # Pass manager instance
            client_id: str,
            current_time: float,
            window_size: int,
            max_requests: int
    ) -> bool:
        """Check rate limit using Redis asynchronously"""
        # Use prefix from config
        key = f"{self.config.redis.rate_limit_prefix}{client_id}"

        try:
            # Use pipelining for atomic increment and expire
            async with redis_manager.client.pipeline(transaction=True) as pipe:
                # Increment and get current count
                pipe.incr(key, 1)
                # Set expiry only if key is new (count was 1 before incr)
                pipe.expire(key, window_size, nx=True) # nx=True sets expire only if key has no expiry
                results = await pipe.execute()

            count = results[0] # Result of incr

            # Alternative if expire nx isn't available/desired:
            # count_result = await redis_manager.increment(key, 1, prefix="") # Await async increment
            # count = int(count_result) if count_result is not None else max_requests + 1 # Assume error if None
            # Set expiry on first request using count
            # if count == 1:
            #     await redis_manager.expire(key, window_size, prefix="") # Await async expire

            return count <= max_requests

        except Exception as e:
            logger.error(f"Async Redis rate limit check failed: {str(e)}")
            return True # Allow request if Redis fails (fail-open)
    # --- End UPDATE 7 ---

    # (In-memory check remains synchronous, as it's CPU-bound and fast)
    def _check_rate_limit_memory(
            self,
            client_id: str,
            current_time: float,
            window_size: int,
            max_requests: int
    ) -> bool:
        """Check rate limit using in-memory store"""
        # Clean old requests (logic unchanged)
        cutoff_time = current_time - window_size
        requests = self.memory_store[client_id]
        # Keep only timestamps within the window
        valid_requests = [t for t in requests if t > cutoff_time]
        self.memory_store[client_id] = valid_requests

        # Check if limit exceeded
        if len(valid_requests) >= max_requests:
            return False

        # Add current request timestamp
        self.memory_store[client_id].append(current_time)
        return True



