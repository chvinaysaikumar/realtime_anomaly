"""
Redis State Manager (Asyncio-Compatible)
Manages distributed state using Redis with connection pooling and retry logic
"""

import json
import time
import asyncio # <-- ADDED asyncio
from typing import Optional, Any, Dict, List, Union
from contextlib import contextmanager, asynccontextmanager # <-- ADDED asynccontextmanager
import redis.asyncio as aioredis
from redis.exceptions import RedisError, ConnectionError as RedisConnectionError # <-- CHANGED import source

from src.utilities.logging_setup import get_logger, log_performance
# --- UPDATE 1: Import the AsyncCircuitBreaker ---
from src.utilities.circuit_breaker import AsyncCircuitBreaker, CircuitBreakerOpenError # <-- CHANGED
# --- End of UPDATE 1 ---
from src.utilities.retry_decorator import retry
from src.utilities.metrics import observe_histogram, increment_counter

logger = get_logger(__name__)


# --- UPDATE 2: Rename class for clarity ---
class AsyncRedisManager:
    # --- End of UPDATE 2 ---
    """
    Singleton Async Redis manager with connection pooling and state management
    """

    _instance: Optional['AsyncRedisManager'] = None # Changed type hint
    _initialized = False

    # --- UPDATE 3: Remove redundant _new_ ---
    # def _new_(cls): ... # REMOVED for simplicity, module-level getter is sufficient
    # --- End of UPDATE 3 ---

    def __init__(self):
        if not self._initialized:
            # --- UPDATE 4: Use aioredis client type ---
            self.client: Optional[aioredis.Redis] = None
            # --- End of UPDATE 4 ---
            self.pool = None # aioredis handles pooling internally
            self.config = None
            # --- UPDATE 5: Use AsyncCircuitBreaker ---
            self._circuit_breaker = AsyncCircuitBreaker( # CHANGED
                failure_threshold=5,
                recovery_timeout=60,
                expected_exception=RedisError,
                name="redis_manager"
            )
            # --- End of UPDATE 5 ---
            AsyncRedisManager._initialized = True # Changed class name

    # --- UPDATE 6: Make initialize async ---
    async def initialize(self, config) -> None:
        # --- End of UPDATE 6 ---
        """
        Initialize Redis connection pool using aioredis

        Args:
            config: Configuration object with Redis settings
        """
        if self.client is not None:
            logger.warning("Redis already initialized")
            return

        try:
            self.config = config

            # --- UPDATE 7: Use aioredis.from_url for client creation ---
            # aioredis manages the pool internally based on max_connections
            self.client = aioredis.from_url(
                config.redis.connection_string,
                max_connections=config.redis.connection_pool_max_connections,
                decode_responses=True, # Set decode_responses here
                encoding='utf-8',
                socket_timeout=config.redis.socket_timeout,
                socket_connect_timeout=config.redis.socket_connect_timeout,
                socket_keepalive=config.redis.socket_keepalive,
            )
            # --- End of UPDATE 7 ---

            # Test connection (must be awaited)
            await self._test_connection()

            logger.info(
                "Async Redis (aioredis) initialized successfully",
                extra={
                    'host': config.redis.host,
                    'port': config.redis.port,
                    'db': config.redis.db
                }
            )

        except Exception as e:
            logger.error(f"Failed to initialize Redis: {str(e)}", exc_info=True)
            raise

    # --- UPDATE 8: Make _test_connection async ---
    @retry(max_attempts=3, backoff_factor=2, exceptions=(RedisConnectionError,))
    async def _test_connection(self) -> None:
        """Test Redis connection"""
        try:
            # Must await the async ping
            await self.client.ping()
            logger.info("Redis connection test successful")
        except Exception as e:
            logger.error(f"Redis connection test failed: {str(e)}")
            raise
    # --- End of UPDATE 8 ---

    # --- UPDATE 9: Make ALL Redis methods async, await calls, use async CB ---
    @log_performance(threshold_ms=10)
    async def set(
            self,
            key: str,
            value: Any,
            ttl: Optional[int] = None,
            prefix: Optional[str] = None
    ) -> bool:
        """
        Set a value in Redis asynchronously
        """
        start_time = time.time()
        full_key = f"{prefix}:{key}" if prefix else key
        try:
            if isinstance(value, (dict, list)):
                value = json.dumps(value)

            # Use async circuit breaker and await client calls
            async def _set():
                if ttl:
                    # await the aioredis call
                    return await self.client.setex(full_key, ttl, value)
                else:
                    # await the aioredis call
                    return await self.client.set(full_key, value)

            # await the async circuit breaker call
            result = await self._circuit_breaker.call(_set)

            # (Metrics logging is UNCHANGED)
            duration_ms = (time.time() - start_time) * 1000
            observe_histogram(
                'redis_operation_duration_seconds',
                duration_ms / 1000,  # convert ms to seconds
                {'operation': 'set'}
            )
            increment_counter(
                'redis_operations_total',
                {'operation': 'set', 'status': 'success'}
            )
            logger.debug(
                f"Redis SET: {full_key}",
                extra={'key': full_key, 'ttl': ttl, 'duration_ms': round(duration_ms, 2)}
            )

            return bool(result)
        # Catch CircuitBreakerOpenError as well
        except (RedisError, CircuitBreakerOpenError) as e:
            # (Error metrics logging is UNCHANGED)
            increment_counter(
                'redis_operations_total',
                {'operation': 'set', 'status': 'failed'}
            )
            logger.error(f"Redis SET failed: {str(e)}", extra={'key': full_key}, exc_info=True)
            return False

    @log_performance(threshold_ms=10)
    async def get(
            self,
            key: str,
            prefix: Optional[str] = None,
            deserialize: bool = True
    ) -> Optional[Any]:
        """
        Get a value from Redis asynchronously
        """
        start_time = time.time()
        full_key = f"{prefix}:{key}" if prefix else key
        try:
            async def _get():
                # await the aioredis call
                return await self.client.get(full_key)

            # await the async circuit breaker call
            value = await self._circuit_breaker.call(_get)

            # (Metrics logging is UNCHANGED)
            duration_ms = (time.time() - start_time) * 1000
            observe_histogram(
                'redis_operation_duration_seconds',
                duration_ms / 1000,
                {'operation': 'get'}
            )
            increment_counter(
                'redis_operations_total',
                {'operation': 'get', 'status': 'success'}
            )
            logger.debug(
                f"Redis GET: {full_key}",
                extra={'key': full_key, 'duration_ms': round(duration_ms, 2)}
            )

            if value and deserialize:
                try:
                    value = json.loads(value)
                except (json.JSONDecodeError, TypeError):
                    pass
            return value
        # Catch CircuitBreakerOpenError as well
        except (RedisError, CircuitBreakerOpenError) as e:
            # (Error metrics and logging are UNCHANGED)
            increment_counter(
                'redis_operations_total',
                {'operation': 'get', 'status': 'failed'}
            )
            logger.error(f"Redis GET failed: {str(e)}", extra={'key': full_key}, exc_info=True)
            return None

    async def delete(self, key: str, prefix: Optional[str] = None) -> bool: # Make async
        """
        Delete a key from Redis asynchronously
        """
        full_key = f"{prefix}:{key}" if prefix else key
        try:
            async def _delete():
                # await the aioredis call
                return await self.client.delete(full_key)
            # await the async circuit breaker call
            result = await self._circuit_breaker.call(_delete)
            # (Metrics and logging are UNCHANGED)
            increment_counter('redis_operations_total', {'operation': 'delete', 'status': 'success'})
            logger.debug(f"Redis DELETE: {full_key}", extra={'key': full_key})
            return result > 0
        # Catch CircuitBreakerOpenError as well
        except (RedisError, CircuitBreakerOpenError) as e:
            # (Error metrics and logging are UNCHANGED)
            increment_counter('redis_operations_total', {'operation': 'delete', 'status': 'failed'})
            logger.error(f"Redis DELETE failed: {str(e)}", extra={'key': full_key}, exc_info=True)
            return False

    async def exists(self, key: str, prefix: Optional[str] = None) -> bool: # Make async
        """Check if a key exists in Redis asynchronously"""
        full_key = f"{prefix}:{key}" if prefix else key
        try:
            async def _exists():
                # await the aioredis call
                return await self.client.exists(full_key)
            # await the async circuit breaker call
            result = await self._circuit_breaker.call(_exists)
            return result > 0
        # Catch CircuitBreakerOpenError as well
        except (RedisError, CircuitBreakerOpenError) as e:
            logger.error(f"Redis EXISTS failed: {str(e)}", extra={'key': full_key})
            return False

    async def increment(self, key: str, amount: int = 1, prefix: Optional[str] = None) -> Optional[int]: # Make async
        """
        Increment a counter in Redis asynchronously
        """
        full_key = f"{prefix}:{key}" if prefix else key
        try:
            async def _incr():
                # await the aioredis call
                return await self.client.incrby(full_key, amount)
            # await the async circuit breaker call
            result = await self._circuit_breaker.call(_incr)
            # (Logging is UNCHANGED)
            logger.debug(f"Redis INCR: {full_key}", extra={'key': full_key, 'amount': amount})
            return result
        # Catch CircuitBreakerOpenError as well
        except (RedisError, CircuitBreakerOpenError) as e:
            logger.error(f"Redis INCR failed: {str(e)}", extra={'key': full_key})
            return None

    async def hset(self, name: str, key: str, value: Any, prefix: Optional[str] = None) -> bool: # Make async
        """
        Set a hash field asynchronously
        """
        full_name = f"{prefix}:{name}" if prefix else name
        try:
            if isinstance(value, (dict, list)):
                value = json.dumps(value)
            async def _hset():
                # await the aioredis call
                return await self.client.hset(full_name, key, value)
            # await the async circuit breaker call
            result = await self._circuit_breaker.call(_hset)
            # (Logging is UNCHANGED)
            logger.debug(f"Redis HSET: {full_name}", extra={'name': full_name, 'key': key})
            return result is not None # hset returns 1 if new field, 0 if updated
        # Catch CircuitBreakerOpenError as well
        except (RedisError, CircuitBreakerOpenError) as e:
            logger.error(f"Redis HSET failed: {str(e)}", extra={'name': full_name, 'key': key})
            return False

    async def hget( # Make async
            self,
            name: str,
            key: str,
            prefix: Optional[str] = None,
            deserialize: bool = True
    ) -> Optional[Any]:
        """
        Get a hash field asynchronously
        """
        full_name = f"{prefix}:{name}" if prefix else name
        try:
            async def _hget():
                # await the aioredis call
                return await self.client.hget(full_name, key)
            # await the async circuit breaker call
            value = await self._circuit_breaker.call(_hget)
            if value and deserialize:
                try:
                    value = json.loads(value)
                except (json.JSONDecodeError, TypeError):
                    pass
            return value
        # Catch CircuitBreakerOpenError as well
        except (RedisError, CircuitBreakerOpenError) as e:
            logger.error(f"Redis HGET failed: {str(e)}", extra={'name': full_name, 'key': key})
            return None

    async def hgetall(self, name: str, prefix: Optional[str] = None) -> Dict[str, Any]: # Make async
        """Get all fields from a hash asynchronously"""
        full_name = f"{prefix}:{name}" if prefix else name
        try:
            async def _hgetall():
                # await the aioredis call
                return await self.client.hgetall(full_name)
            # await the async circuit breaker call
            return await self._circuit_breaker.call(_hgetall) or {}
        # Catch CircuitBreakerOpenError as well
        except (RedisError, CircuitBreakerOpenError) as e:
            logger.error(f"Redis HGETALL failed: {str(e)}", extra={'name': full_name})
            return {}

    async def lpush(self, key: str, *values, prefix: Optional[str] = None) -> Optional[int]: # Make async
        """Push values to the left of a list asynchronously"""
        full_key = f"{prefix}:{key}" if prefix else key
        try:
            serialized_values = [
                json.dumps(v) if isinstance(v, (dict, list)) else str(v) # Ensure values are strings for aioredis lpush
                for v in values
            ]
            async def _lpush():
                # await the aioredis call
                return await self.client.lpush(full_key, *serialized_values)
            # await the async circuit breaker call
            return await self._circuit_breaker.call(_lpush)
        # Catch CircuitBreakerOpenError as well
        except (RedisError, CircuitBreakerOpenError) as e:
            logger.error(f"Redis LPUSH failed: {str(e)}", extra={'key': full_key})
            return None

    async def lrange( # Make async
            self,
            key: str,
            start: int = 0,
            end: int = -1,
            prefix: Optional[str] = None,
            deserialize: bool = True
    ) -> List[Any]:
        """Get a range of elements from a list asynchronously"""
        full_key = f"{prefix}:{key}" if prefix else key
        try:
            async def _lrange():
                # await the aioredis call
                return await self.client.lrange(full_key, start, end)
            # await the async circuit breaker call
            values = await self._circuit_breaker.call(_lrange) or []
            if deserialize:
                deserialized = []
                for v in values:
                    try:
                        # Values are already decoded by aioredis if decode_responses=True
                        deserialized.append(json.loads(v))
                    except (json.JSONDecodeError, TypeError):
                        deserialized.append(v) # Append as string if not JSON
                return deserialized
            return values
        # Catch CircuitBreakerOpenError as well
        except (RedisError, CircuitBreakerOpenError) as e:
            logger.error(f"Redis LRANGE failed: {str(e)}", extra={'key': full_key})
            return []

    async def expire(self, key: str, seconds: int, prefix: Optional[str] = None) -> bool: # Make async
        """Set a key's time to live asynchronously"""
        full_key = f"{prefix}:{key}" if prefix else key
        try:
            async def _expire():
                # await the aioredis call
                return await self.client.expire(full_key, seconds)
            # await the async circuit breaker call
            return await self._circuit_breaker.call(_expire)
        # Catch CircuitBreakerOpenError as well
        except (RedisError, CircuitBreakerOpenError) as e:
            logger.error(f"Redis EXPIRE failed: {str(e)}", extra={'key': full_key})
            return False

    async def ttl(self, key: str, prefix: Optional[str] = None) -> int: # Make async
        """Get the time to live for a key asynchronously"""
        full_key = f"{prefix}:{key}" if prefix else key
        try:
            async def _ttl():
                # await the aioredis call
                return await self.client.ttl(full_key)
            # await the async circuit breaker call
            return await self._circuit_breaker.call(_ttl)
        # Catch CircuitBreakerOpenError as well
        except (RedisError, CircuitBreakerOpenError) as e:
            logger.error(f"Redis TTL failed: {str(e)}", extra={'key': full_key})
            return -2

    # (flush_db is UNCHANGED in logic, just made async)
    async def flush_db(self) -> bool: # Make async
        try:
            async def _flushdb():
                return await self.client.flushdb()
            result = await self._circuit_breaker.call(_flushdb)
            logger.warning("Redis database flushed")
            return result
        except (RedisError, CircuitBreakerOpenError) as e:
            logger.error(f"Redis FLUSHDB failed: {str(e)}")
            return False

    # (get_info is UNCHANGED in logic, just made async)
    async def get_info(self) -> Dict[str, Any]: # Make async
        try:
            async def _info():
                return await self.client.info()
            return await self._circuit_breaker.call(_info)
        except (RedisError, CircuitBreakerOpenError) as e:
            logger.error(f"Redis INFO failed: {str(e)}")
            return {}

    # (health_check is UNCHANGED in logic, just made async)
    async def health_check(self) -> Dict[str, Any]: # Make async
        """Check Redis health asynchronously"""
        try:
            start_time = time.time()
            async def _ping():
                return await self.client.ping()

            ping_result = await self._circuit_breaker.call(_ping)
            response_time_ms = (time.time() - start_time) * 1000

            # Must await get_info now
            info = await self.get_info()

            health_status = {
                'status': 'healthy' if ping_result else 'unhealthy',
                'response_time_ms': round(response_time_ms, 2),
                'connected_clients': info.get('connected_clients', 0),
                'used_memory_human': info.get('used_memory_human', 'N/A'),
                'uptime_in_seconds': info.get('uptime_in_seconds', 0),
                'circuit_breaker': self._circuit_breaker.get_status() # get_status is still sync
            }
            logger.info("Redis health check passed", extra=health_status)
            return health_status
        except Exception as e:
            health_status = {'status': 'unhealthy', 'error': str(e)}
            logger.error("Redis health check failed", extra=health_status)
            return health_status

    # (close is UNCHANGED in logic, just made async)
    async def close(self) -> None: # Make async
        """Close Redis connection pool asynchronously"""
        if self.client:
            # Use aclose for aioredis >= 2.0
            await self.client.aclose()
        # No pool.disconnect() needed with aioredis.from_url
        logger.info("Redis connection closed")
# --- End of UPDATE 9 ---


# Global Redis manager instance
# --- UPDATE 10: Update type hint ---
_redis_manager: Optional[AsyncRedisManager] = None
# --- End of UPDATE 10 ---

# --- UPDATE 11: Remove implicit initialization ---
def get_redis_manager() -> AsyncRedisManager: # Update return type hint
    """Get or create the global Redis manager"""
    global _redis_manager
    if _redis_manager is None:
        _redis_manager = AsyncRedisManager() # Changed class name
        # REMOVED implicit initialization block
        # Initialization MUST happen explicitly at app startup
    return _redis_manager
# --- End of UPDATE 11 ---

# --- UPDATE 12: Make getter async and check initialization ---
async def get_redis_client() -> aioredis.Redis: # Make async, update return type
    """Get Redis client from manager asynchronously"""
    manager = get_redis_manager()
    if manager.client is None:
        # Better to raise an error if not initialized
        logger.critical("FATAL: Redis manager accessed before initialization!")
        raise RuntimeError("Redis Manager has not been initialized. Call initialize() first.")
    # Ensure client is connected (optional, adds overhead)
    # try:
    #     await manager.client.ping()
    # except RedisConnectionError:
    #     logger.error("Redis client disconnected, attempting reconnect or raise...")
    #     # Handle reconnection logic or raise specific error
    #     raise
    return manager.client
# --- End of UPDATE 12 ---


# --- UPDATE 13: Make ALL convenience functions async and use await ---
async def set_value(key: str, value: Any, ttl: Optional[int] = None, prefix: Optional[str] = None) -> bool:
    """Convenience function to set a value asynchronously"""
    manager = get_redis_manager()
    return await manager.set(key, value, ttl, prefix)

async def get_value(key: str, prefix: Optional[str] = None, deserialize: bool = True) -> Optional[Any]:
    """Convenience function to get a value asynchronously"""
    manager = get_redis_manager()
    return await manager.get(key, prefix, deserialize)

async def delete_value(key: str, prefix: Optional[str] = None) -> bool:
    """Convenience function to delete a value asynchronously"""
    manager = get_redis_manager()
    return await manager.delete(key, prefix)

async def set_with_ttl(key: str, value: Any, ttl: int, prefix: Optional[str] = None) -> bool:
    """Set a value with TTL asynchronously"""
    return await set_value(key, value, ttl, prefix) # Use await

async def increment_value(key: str, amount: int = 1, prefix: Optional[str] = None) -> Optional[int]:
    """Increment a counter asynchronously"""
    manager = get_redis_manager()
    return await manager.increment(key, amount, prefix)

async def get_hash(name: str, key: str, prefix: Optional[str] = None) -> Optional[Any]:
    """Get a hash field asynchronously"""
    manager = get_redis_manager()
    return await manager.hget(name, key, prefix)

async def set_hash(name: str, key: str, value: Any, prefix: Optional[str] = None) -> bool:
    """Set a hash field asynchronously"""
    manager = get_redis_manager()
    return await manager.hset(name, key, value, prefix)

async def push_to_list(key: str, *values, prefix: Optional[str] = None) -> Optional[int]:
    """Push values to a list asynchronously"""
    manager = get_redis_manager()
    return await manager.lpush(key, *values, prefix=prefix)

async def get_list(key: str, start: int = 0, end: int = -1, prefix: Optional[str] = None) -> List[Any]:
    """Get a range from a list asynchronously"""
    manager = get_redis_manager()
    return await manager.lrange(key, start, end, prefix)
# --- End of UPDATE 13 ---


# --- UPDATE 14: Make test block async ---
async def main_test(): # Main test function must be async
    """Async test function for Redis manager"""
    # Note: This test requires a running config setup.
    # We will stub it for this example if it fails.
    try:
        from config.config import get_config_instance
        config = get_config_instance()
    except ImportError:
        print("⚠ Could not import config. Using dummy config for testing.")
        # Create a mock config object for testing
        class MockRedisConfig:
            connection_string = "redis://localhost:6379/0"
            connection_pool_max_connections = 10
            socket_timeout = 5
            socket_connect_timeout = 5
            socket_keepalive = True
            host = "localhost"
            port = 6379
            db = 0

        class MockConfig:
            redis = MockRedisConfig()

        config = MockConfig()

    manager = None
    try:
        # Explicitly initialize the manager
        manager = get_redis_manager()
        await manager.initialize(config) # Must await initialization

        # Test set/get (use await)
        await manager.set('test_key', 'test_value', ttl=60)
        value = await manager.get('test_key')
        print(f"✅ Set/Get test: {value}")

        # Test JSON serialization (use await)
        test_dict = {'name': 'test', 'value': 123}
        await manager.set('test_dict', test_dict)
        retrieved_dict = await manager.get('test_dict')
        print(f"✅ JSON test: {retrieved_dict}")

        # Test increment (use await)
        await manager.set('counter', 0)
        new_value = await manager.increment('counter', 5)
        print(f"✅ Increment test: {new_value}")

        # Test hash (use await)
        await manager.hset('test_hash', 'field1', 'value1')
        hash_value = await manager.hget('test_hash', 'field1')
        print(f"✅ Hash test: {hash_value}")

        # Test list (use await)
        await manager.lpush('test_list', 'item1', 'item2', 'item3')
        list_values = await manager.lrange('test_list')
        print(f"✅ List test: {list_values}")

        # Test health check (use await)
        health = await manager.health_check()
        print(f"✅ Health check: {health['status']}")

        # Cleanup (use await)
        await manager.delete('test_key')
        await manager.delete('test_dict')
        await manager.delete('counter')
        await manager.delete('test_hash')
        await manager.delete('test_list')

        print("✅ Async Redis manager test completed")

    except Exception as e:
        print(f"❌ Async Redis manager test failed: {str(e)}")

    finally:
        # Ensure cleanup/close even on failure
        if manager and manager.client:
            await manager.close()
            print("🔌 Redis connection closed.")

if __name__ == "_main_":
    # Run the async test function
    try:
        asyncio.run(main_test())
    except Exception as e:
        print(f"Failed to run asyncio main_test: {e}")

    # --- End of UPDATE 14 ---


