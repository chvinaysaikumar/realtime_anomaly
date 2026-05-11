"""
Asyncio-Compatible Circuit Breaker Pattern
Prevents cascading failures by blocking calls to unstable dependencies
"""

import time
import asyncio
from enum import Enum
from typing import Callable, Any, Optional, Type
from functools import wraps
from dataclasses import dataclass

from src.utilities.logging_setup import get_logger

logger = get_logger(__name__)


# ========================================================================
# ENUMS AND DATA CLASSES
# ========================================================================
class CircuitState(Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


@dataclass
class CircuitBreakerStats:
    total_requests: int = 0
    successful_requests: int = 0
    failed_requests: int = 0
    consecutive_failures: int = 0
    last_failure_time: Optional[float] = None
    state_changed_at: Optional[float] = None


class CircuitBreakerError(Exception):
    pass


class CircuitBreakerOpenError(CircuitBreakerError):
    def __init__(self, message: str = "Circuit breaker is OPEN", retry_after: Optional[float] = None):
        self.retry_after = retry_after
        super().__init__(message)


# ========================================================================
# ASYNC CIRCUIT BREAKER CLASS
# ========================================================================
class AsyncCircuitBreaker:
    def __init__(
            self,
            failure_threshold: int = 5,
            recovery_timeout: float = 60,
            expected_exception: Type[Exception] = Exception,
            success_threshold: int = 2,
            name: Optional[str] = None,
    ):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.expected_exception = expected_exception
        self.success_threshold = success_threshold
        self.name = name or "unnamed"

        self._state = CircuitState.CLOSED
        self._stats = CircuitBreakerStats()
        self._lock = asyncio.Lock()
        self._half_open_successes = 0

        logger.info(
            f"AsyncCircuitBreaker '{self.name}' initialized",
            extra={
                "failure_threshold": failure_threshold,
                "recovery_timeout": recovery_timeout,
                "expected_exception": expected_exception.__name__,
            },
        )

    @property
    def state(self) -> CircuitState:
        return self._state

    @property
    def stats(self) -> CircuitBreakerStats:
        return self._stats

    def _should_attempt_reset(self) -> bool:
        if self._stats.last_failure_time is None:
            return True
        return (time.time() - self._stats.last_failure_time) >= self.recovery_timeout

    # ====================================================================
    # INTERNAL STATE METHODS
    # ====================================================================
    async def _record_success(self) -> None:
        async with self._lock:
            self._stats.total_requests += 1
            self._stats.successful_requests += 1
            self._stats.consecutive_failures = 0

            if self._state == CircuitState.HALF_OPEN:
                self._half_open_successes += 1
                if self._half_open_successes >= self.success_threshold:
                    await self._close_circuit()

            logger.debug(f"Circuit breaker '{self.name}' success recorded")

    async def _record_failure(self, exception: Exception) -> None:
        async with self._lock:
            self._stats.total_requests += 1
            self._stats.failed_requests += 1
            self._stats.consecutive_failures += 1
            self._stats.last_failure_time = time.time()

            if self._state == CircuitState.HALF_OPEN:
                await self._open_circuit()
            elif self._stats.consecutive_failures >= self.failure_threshold:
                await self._open_circuit()

            logger.warning(f"Circuit breaker '{self.name}' failure recorded: {exception}")

    async def _open_circuit(self) -> None:
        if self._state != CircuitState.OPEN:
            self._state = CircuitState.OPEN
            self._stats.state_changed_at = time.time()
            self._half_open_successes = 0
            logger.error(f"Circuit breaker '{self.name}' OPENED")

    async def _close_circuit(self) -> None:
        if self._state != CircuitState.CLOSED:
            self._state = CircuitState.CLOSED
            self._stats.state_changed_at = time.time()
            self._stats.consecutive_failures = 0
            self._half_open_successes = 0
            logger.info(f"Circuit breaker '{self.name}' CLOSED")

    async def _half_open_circuit(self) -> None:
        if self._state != CircuitState.HALF_OPEN:
            self._state = CircuitState.HALF_OPEN
            self._stats.state_changed_at = time.time()
            self._half_open_successes = 0
            logger.info(f"Circuit breaker '{self.name}' HALF_OPEN")

    # ====================================================================
    # CORE LOGIC
    # ====================================================================
    async def call(self, func: Callable, *args, **kwargs) -> Any:
        if self._state == CircuitState.OPEN:
            async with self._lock:
                if self._should_attempt_reset():
                    await self._half_open_circuit()
                else:
                    retry_after = self.recovery_timeout - (time.time() - self._stats.last_failure_time)
                    raise CircuitBreakerOpenError(f"Circuit breaker '{self.name}' is OPEN", retry_after=retry_after)

        try:
            result = await func(*args, **kwargs)
            await self._record_success()
            return result

        except self.expected_exception as e:
            await self._record_failure(e)
            raise

        except Exception as e:
            logger.error(f"Unexpected exception in circuit breaker '{self.name}': {e}")
            await self._record_failure(e)
            raise

    async def reset(self) -> None:
        async with self._lock:
            await self._close_circuit()
            self._stats = CircuitBreakerStats()
            logger.info(f"Circuit breaker '{self.name}' manually reset")

    def get_status(self) -> dict:
        return {
            "name": self.name,
            "state": self._state.value,
            "failure_threshold": self.failure_threshold,
            "recovery_timeout": self.recovery_timeout,
            "stats": self._stats.__dict__,
        }


# ========================================================================
# DECORATOR + GLOBAL REGISTRY
# ========================================================================
_circuit_breakers: dict[str, AsyncCircuitBreaker] = {}


def get_circuit_breaker(name: str) -> Optional[AsyncCircuitBreaker]:
    breaker = _circuit_breakers.get(name)
    if breaker and not isinstance(breaker, AsyncCircuitBreaker):
        logger.error(f"Retrieved breaker '{name}' is not an AsyncCircuitBreaker")
        return None
    return breaker


def register_circuit_breaker(name: str, breaker: AsyncCircuitBreaker) -> None:
    if not isinstance(breaker, AsyncCircuitBreaker):
        raise TypeError("Only AsyncCircuitBreaker instances can be registered.")
    _circuit_breakers[name] = breaker
    logger.info(f"Circuit breaker '{name}' registered")


def get_all_circuit_breakers_status() -> dict:
    return {name: breaker.get_status() for name, breaker in _circuit_breakers.items()}


def async_circuit_breaker(
        failure_threshold: int = 5,
        recovery_timeout: float = 60,
        expected_exception: Type[Exception] = Exception,
        name: Optional[str] = None,
):
    def decorator(func: Callable) -> Callable:
        if not asyncio.iscoroutinefunction(func):
            raise TypeError(f"Function {func.__name__} must be async to use @async_circuit_breaker")

        breaker_name = name or f"{func.__module__}.{func.__name__}"
        breaker = get_circuit_breaker(breaker_name)

        if breaker is None:
            breaker = AsyncCircuitBreaker(
                failure_threshold=failure_threshold,
                recovery_timeout=recovery_timeout,
                expected_exception=expected_exception,
                name=breaker_name,
            )
            register_circuit_breaker(breaker_name, breaker)

        @wraps(func)
        async def wrapper(*args, **kwargs):
            return await breaker.call(func, *args, **kwargs)

        wrapper.circuit_breaker = breaker
        return wrapper

    return decorator


# ========================================================================
# SELF TEST (if run directly)
# ========================================================================
if __name__ == "__main__":
    import random

    call_count = 0

    @async_circuit_breaker(failure_threshold=3, recovery_timeout=5, name="test_service")
    async def unreliable_service():
        global call_count
        call_count += 1
        logger.info(f"Calling unreliable_service (attempt {call_count})")
        await asyncio.sleep(0.1)
        if call_count <= 5:
            raise ValueError(f"Service failure #{call_count}")
        return f"Success! (call #{call_count})"

    async def main_test():
        print("Testing Async Circuit Breaker...")
        for i in range(15):
            try:
                result = await unreliable_service()
                print(f"✅ Call {i+1}: {result}")
            except CircuitBreakerOpenError as e:
                print(f"⛔ Call {i+1}: Circuit OPEN (retry after {e.retry_after:.1f}s)")
            except ValueError as e:
                print(f"❌ Call {i+1}: {str(e)}")
            except Exception as e:
                print(f"💥 Call {i+1}: Unexpected Error! {str(e)}")
            await asyncio.sleep(0.5)

        if hasattr(unreliable_service, "circuit_breaker"):
            status = unreliable_service.circuit_breaker.get_status()
            print(f"\n📊 Final Status: {status}")
        print("✅ Async circuit breaker test completed")

    asyncio.run(main_test())
