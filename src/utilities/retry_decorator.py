"""
Retry Decorator with Exponential Backoff
Automatically retries failed operations with configurable backoff strategies
"""

import time
import random
from typing import Callable, Any, Optional, Tuple, Type
from functools import wraps
import asyncio

from src.utilities.logging_setup import get_logger

logger = get_logger(__name__)


class RetryError(Exception):
    """Exception raised when all retry attempts are exhausted"""

    def __init__(self, message: str, attempts: int, last_exception: Exception):
        self.attempts = attempts
        self.last_exception = last_exception
        super().__init__(f"{message} after {attempts} attempts. Last error: {str(last_exception)}")


def exponential_backoff(
    attempt: int,
    base_delay: float = 1.0,
    max_delay: float = 60.0,
    exponential_base: float = 2.0,
    jitter: bool = True
) -> float:
    """
    Calculate exponential backoff delay

    Args:
        attempt: Current attempt number (starting from 1)
        base_delay: Base delay in seconds
        max_delay: Maximum delay in seconds
        exponential_base: Base for exponential calculation
        jitter: Add random jitter to prevent thundering herd

    Returns:
        Delay in seconds
    """
    delay = min(base_delay * (exponential_base ** (attempt - 1)), max_delay)

    if jitter:
        # Add jitter: random value between 0 and delay
        delay = random.uniform(0, delay)

    return delay


def retry(
    max_attempts: int = 3,
    backoff_factor: float = 2.0,
    max_delay: float = 60.0,
    exceptions: Tuple[Type[Exception], ...] = (Exception,),
    on_retry: Optional[Callable] = None,
    raise_on_failure: bool = True
):
    """
    Decorator for retrying a function with exponential backoff

    Args:
        max_attempts: Maximum number of retry attempts
        backoff_factor: Exponential backoff factor
        max_delay: Maximum delay between retries
        exceptions: Tuple of exceptions to catch and retry
        on_retry: Callback function called on each retry (receives attempt number and exception)
        raise_on_failure: If True, raise RetryError after all attempts fail

    Usage:
        @retry(max_attempts=3, backoff_factor=2)
        def my_function():
            ...
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def sync_wrapper(*args, **kwargs) -> Any:
            last_exception = None

            for attempt in range(1, max_attempts + 1):
                try:
                    result = func(*args, **kwargs)

                    # Log success if this wasn't the first attempt
                    if attempt > 1:
                        logger.info(
                            f"Function '{func.__name__}' succeeded on attempt {attempt}",
                            extra={
                                'function': func.__name__,
                                'attempt': attempt,
                                'max_attempts': max_attempts
                            }
                        )

                    return result

                except exceptions as e:
                    last_exception = e

                    if attempt == max_attempts:
                        # Last attempt failed
                        logger.error(
                            f"Function '{func.__name__}' failed after {max_attempts} attempts",
                            extra={
                                'function': func.__name__,
                                'attempts': max_attempts,
                                'error': str(e)
                            },
                            exc_info=True
                        )

                        if raise_on_failure:
                            raise RetryError(
                                f"Function '{func.__name__}' failed",
                                attempts=max_attempts,
                                last_exception=e
                            )
                        else:
                            return None

                    # Calculate delay
                    delay = exponential_backoff(
                        attempt=attempt,
                        base_delay=1.0,
                        max_delay=max_delay,
                        exponential_base=backoff_factor,
                        jitter=True
                    )

                    logger.warning(
                        f"Function '{func.__name__}' failed on attempt {attempt}, retrying in {delay:.2f}s",
                        extra={
                            'function': func.__name__,
                            'attempt': attempt,
                            'max_attempts': max_attempts,
                            'delay': delay,
                            'error': str(e)
                        }
                    )

                    # Call retry callback if provided
                    if on_retry:
                        try:
                            on_retry(attempt, e)
                        except Exception as callback_error:
                            logger.error(f"Retry callback failed: {callback_error}")

                    # Wait before retrying
                    time.sleep(delay)

        @wraps(func)
        async def async_wrapper(*args, **kwargs) -> Any:
            last_exception = None

            for attempt in range(1, max_attempts + 1):
                try:
                    result = await func(*args, **kwargs)

                    if attempt > 1:
                        logger.info(
                            f"Async function '{func.__name__}' succeeded on attempt {attempt}",
                            extra={
                                'function': func.__name__,
                                'attempt': attempt,
                                'max_attempts': max_attempts
                            }
                        )

                    return result

                except exceptions as e:
                    last_exception = e

                    if attempt == max_attempts:
                        logger.error(
                            f"Async function '{func.__name__}' failed after {max_attempts} attempts",
                            extra={
                                'function': func.__name__,
                                'attempts': max_attempts,
                                'error': str(e)
                            },
                            exc_info=True
                        )

                        if raise_on_failure:
                            raise RetryError(
                                f"Async function '{func.__name__}' failed",
                                attempts=max_attempts,
                                last_exception=e
                            )
                        else:
                            return None

                    delay = exponential_backoff(
                        attempt=attempt,
                        base_delay=1.0,
                        max_delay=max_delay,
                        exponential_base=backoff_factor,
                        jitter=True
                    )

                    logger.warning(
                        f"Async function '{func.__name__}' failed on attempt {attempt}, retrying in {delay:.2f}s",
                        extra={
                            'function': func.__name__,
                            'attempt': attempt,
                            'max_attempts': max_attempts,
                            'delay': delay,
                            'error': str(e)
                        }
                    )

                    if on_retry:
                        try:
                            on_retry(attempt, e)
                        except Exception as callback_error:
                            logger.error(f"Retry callback failed: {callback_error}")

                    await asyncio.sleep(delay)

        # Return appropriate wrapper based on function type
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        else:
            return sync_wrapper

    return decorator


def retry_with_backoff(
    func: Callable,
    max_attempts: int = 3,
    backoff_factor: float = 2.0,
    exceptions: Tuple[Type[Exception], ...] = (Exception,),
    *args,
    **kwargs
) -> Any:
    """
    Retry a function call with exponential backoff (non-decorator version)

    Args:
        func: Function to retry
        max_attempts: Maximum number of attempts
        backoff_factor: Exponential backoff factor
        exceptions: Exceptions to catch
        *args: Arguments for func
        **kwargs: Keyword arguments for func

    Returns:
        Result of successful function call
    """
    last_exception = None

    for attempt in range(1, max_attempts + 1):
        try:
            return func(*args, **kwargs)

        except exceptions as e:
            last_exception = e

            if attempt == max_attempts:
                raise RetryError(
                    f"Function failed",
                    attempts=max_attempts,
                    last_exception=e
                )

            delay = exponential_backoff(
                attempt=attempt,
                base_delay=1.0,
                max_delay=60.0,
                exponential_base=backoff_factor
            )

            logger.warning(
                f"Retry attempt {attempt} failed, waiting {delay:.2f}s",
                extra={'attempt': attempt, 'error': str(e)}
            )

            time.sleep(delay)


async def async_retry_with_backoff(
    func: Callable,
    max_attempts: int = 3,
    backoff_factor: float = 2.0,
    exceptions: Tuple[Type[Exception], ...] = (Exception,),
    *args,
    **kwargs
) -> Any:
    """
    Async version of retry_with_backoff
    """
    last_exception = None

    for attempt in range(1, max_attempts + 1):
        try:
            return await func(*args, **kwargs)

        except exceptions as e:
            last_exception = e

            if attempt == max_attempts:
                raise RetryError(
                    f"Async function failed",
                    attempts=max_attempts,
                    last_exception=e
                )

            delay = exponential_backoff(
                attempt=attempt,
                base_delay=1.0,
                max_delay=60.0,
                exponential_base=backoff_factor
            )

            logger.warning(
                f"Async retry attempt {attempt} failed, waiting {delay:.2f}s",
                extra={'attempt': attempt, 'error': str(e)}
            )

            await asyncio.sleep(delay)


class RetryStrategy:
    """
    Configurable retry strategy class
    """

    def __init__(
        self,
        max_attempts: int = 3,
        base_delay: float = 1.0,
        max_delay: float = 60.0,
        backoff_factor: float = 2.0,
        jitter: bool = True,
        exceptions: Tuple[Type[Exception], ...] = (Exception,)
    ):
        self.max_attempts = max_attempts
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.backoff_factor = backoff_factor
        self.jitter = jitter
        self.exceptions = exceptions

    def execute(self, func: Callable, *args, **kwargs) -> Any:
        """Execute function with retry strategy"""
        last_exception = None

        for attempt in range(1, self.max_attempts + 1):
            try:
                return func(*args, **kwargs)

            except self.exceptions as e:
                last_exception = e

                if attempt == self.max_attempts:
                    raise RetryError(
                        f"Function failed",
                        attempts=self.max_attempts,
                        last_exception=e
                    )

                delay = exponential_backoff(
                    attempt=attempt,
                    base_delay=self.base_delay,
                    max_delay=self.max_delay,
                    exponential_base=self.backoff_factor,
                    jitter=self.jitter
                )

                time.sleep(delay)

    async def async_execute(self, func: Callable, *args, **kwargs) -> Any:
        """Execute async function with retry strategy"""
        last_exception = None

        for attempt in range(1, self.max_attempts + 1):
            try:
                return await func(*args, **kwargs)

            except self.exceptions as e:
                last_exception = e

                if attempt == self.max_attempts:
                    raise RetryError(
                        f"Async function failed",
                        attempts=self.max_attempts,
                        last_exception=e
                    )

                delay = exponential_backoff(
                    attempt=attempt,
                    base_delay=self.base_delay,
                    max_delay=self.max_delay,
                    exponential_base=self.backoff_factor,
                    jitter=self.jitter
                )

                await asyncio.sleep(delay)


if __name__ == "__main__":
    # Test retry decorator
    attempt_count = 0

    @retry(max_attempts=5, backoff_factor=2, exceptions=(ValueError,))
    def unreliable_function():
        global attempt_count
        attempt_count += 1

        if attempt_count < 3:
            raise ValueError(f"Attempt {attempt_count} failed")

        return f"Success on attempt {attempt_count}!"

    print("Testing retry decorator...")
    try:
        result = unreliable_function()
        print(f"✅ {result}")
    except RetryError as e:
        print(f"❌ All retries exhausted: {e}")

    # Test exponential backoff
    print("\nTesting exponential backoff delays:")
    for i in range(1, 6):
        delay = exponential_backoff(i, base_delay=1.0, max_delay=60.0, exponential_base=2.0, jitter=False)
        print(f"Attempt {i}: {delay:.2f}s delay")

    print("\n✅ Retry decorator test completed")




