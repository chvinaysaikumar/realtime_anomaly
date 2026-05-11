"""
Utilities Package
Shared utility functions and classes for the application
"""

from .kafka_utils import (
    AsyncKafkaProducerManager,
    AsyncKafkaConsumerManager,
    create_kafka_producer,
    create_kafka_consumer,
    publish_message,
    consume_messages
)

from .db_utils import (
    DatabaseManager,
    get_db_session,
    get_async_db_session,
    execute_query,
    execute_async_query
)

from .logging_setup import (
    setup_logging,
    get_logger,
    log_performance,
    log_security_event,
    RateLimitFilter,
    SensitiveDataFilter
)

from .metrics import (
    MetricsCollector,
    track_request,
    track_latency,
    track_error,
    increment_counter,
    set_gauge,
    observe_histogram
)

from .circuit_breaker import (
    AsyncCircuitBreaker,
    CircuitBreakerError,
    CircuitBreakerOpenError,
    async_circuit_breaker
)

from .retry_decorator import (
    retry,
    exponential_backoff,
    RetryError
)

__all__ = [
    # Kafka utilities
    'AsyncKafkaProducerManager',
    'AsyncKafkaConsumerManager',
    'create_kafka_producer',
    'create_kafka_consumer',
    'publish_message',
    'consume_messages',

    # Database utilities
    'DatabaseManager',
    'get_db_session',
    'get_async_db_session',
    'execute_query',
    'execute_async_query',

    # Logging
    'setup_logging',
    'get_logger',
    'log_performance',
    'log_security_event',
    'RateLimitFilter',
    'SensitiveDataFilter',

    # Metrics
    'MetricsCollector',
    'track_request',
    'track_latency',
    'track_error',
    'increment_counter',
    'set_gauge',
    'observe_histogram',

    # Circuit Breaker
    'AsyncCircuitBreaker',
    'CircuitBreakerError',
    'CircuitBreakerOpenError',
    'circuit_breaker',

    # Retry
    'retry',
    'exponential_backoff',
    'RetryError'
]