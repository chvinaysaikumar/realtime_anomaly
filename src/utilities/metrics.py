"""
Metrics Collection Utilities
Provides Prometheus metrics collection and custom metrics tracking
"""

import time
from typing import Optional, Dict, Any, List
from functools import wraps
from prometheus_client import (
    Counter, Gauge, Histogram, Summary,
    CollectorRegistry, generate_latest, CONTENT_TYPE_LATEST
)

from src.utilities.logging_setup import get_logger

logger = get_logger(__name__)


class MetricsCollector:
    """
    Centralized metrics collector using Prometheus
    """

    _instance: Optional['MetricsCollector'] = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if not hasattr(self, 'initialized'):
            self.registry = CollectorRegistry()
            self.metrics: Dict[str, Any] = {}
            self._initialize_default_metrics()
            self.initialized = True

    def _initialize_default_metrics(self) -> None:
        """Initialize default application metrics"""

        # Request metrics
        self.metrics['http_requests_total'] = Counter(
            'http_requests_total',
            'Total HTTP requests',
            ['method', 'endpoint', 'status'],
            registry=self.registry
        )

        self.metrics['http_request_duration_seconds'] = Histogram(
            'http_request_duration_seconds',
            'HTTP request duration in seconds',
            ['method', 'endpoint'],
            registry=self.registry
        )

        # Packet processing metrics
        self.metrics['packets_captured_total'] = Counter(
            'packets_captured_total',
            'Total packets captured',
            ['protocol'],
            registry=self.registry
        )

        self.metrics['packets_processed_total'] = Counter(
            'packets_processed_total',
            'Total packets processed',
            ['protocol', 'status'],
            registry=self.registry
        )

        self.metrics['packet_processing_duration_seconds'] = Histogram(
            'packet_processing_duration_seconds',
            'Packet processing duration',
            ['protocol'],
            registry=self.registry
        )

        # DFA metrics
        self.metrics['dfa_transitions_total'] = Counter(
            'dfa_transitions_total',
            'Total DFA state transitions',
            ['protocol', 'from_state', 'to_state'],
            registry=self.registry
        )

        self.metrics['dfa_violations_total'] = Counter(
            'dfa_violations_total',
            'Total DFA violations detected',
            ['protocol', 'violation_type'],
            registry=self.registry
        )

        # ML model metrics
        self.metrics['ml_predictions_total'] = Counter(
            'ml_predictions_total',
            'Total ML model predictions',
            ['model_name', 'prediction'],
            registry=self.registry
        )

        self.metrics['ml_inference_duration_seconds'] = Histogram(
            'ml_inference_duration_seconds',
            'ML model inference duration',
            ['model_name'],
            registry=self.registry
        )

        # Anomaly detection metrics
        self.metrics['anomalies_detected_total'] = Counter(
            'anomalies_detected_total',
            'Total anomalies detected',
            ['severity', 'type'],
            registry=self.registry
        )

        self.metrics['alerts_generated_total'] = Counter(
            'alerts_generated_total',
            'Total alerts generated',
            ['severity', 'anomaly_type'],  # <--- THIS IS THE FIX
            registry=self.registry
        )

        # Kafka metrics
        self.metrics['kafka_messages_sent_total'] = Counter(
            'kafka_messages_sent_total',
            'Total Kafka messages sent',
            ['topic'],
            registry=self.registry
        )

        self.metrics['kafka_messages_failed_total'] = Counter(
            'kafka_messages_failed_total',
            'Total Kafka messages failed',
            ['topic'],
            registry=self.registry
        )

        self.metrics['kafka_consumer_lag'] = Gauge(
            'kafka_consumer_lag',
            'Kafka consumer lag',
            ['topic', 'partition', 'consumer_group'],
            registry=self.registry
        )

        # Database metrics
        self.metrics['db_connections_active'] = Gauge(
            'db_connections_active',
            'Active database connections',
            registry=self.registry
        )

        self.metrics['db_query_duration_seconds'] = Histogram(
            'db_query_duration_seconds',
            'Database query duration',
            ['operation'],
            registry=self.registry
        )

        # Redis metrics
        self.metrics['redis_operations_total'] = Counter(
            'redis_operations_total',
            'Total Redis operations',
            ['operation', 'status'],
            registry=self.registry
        )

        self.metrics['redis_operation_duration_seconds'] = Histogram(
            'redis_operation_duration_seconds',
            'Redis operation duration',
            ['operation'],
            registry=self.registry
        )

        # System metrics
        self.metrics['system_cpu_usage'] = Gauge(
            'system_cpu_usage',
            'System CPU usage percentage',
            registry=self.registry
        )

        self.metrics['system_memory_usage'] = Gauge(
            'system_memory_usage',
            'System memory usage in bytes',
            registry=self.registry
        )

        self.metrics['queue_size'] = Gauge(
            'queue_size',
            'Queue size',
            ['queue_name'],
            registry=self.registry
        )

        logger.info("Metrics collector initialized with default metrics")

    def get_metric(self, name: str) -> Optional[Any]:
        """Get a metric by name"""
        return self.metrics.get(name)

    def register_metric(self, name: str, metric: Any) -> None:
        """Register a custom metric"""
        self.metrics[name] = metric
        logger.info(f"Custom metric registered: {name}")

    def export_metrics(self) -> bytes:
        """Export metrics in Prometheus format"""
        return generate_latest(self.registry)

    def get_content_type(self) -> str:
        """Get Prometheus content type"""
        return CONTENT_TYPE_LATEST


# Global metrics collector instance
_metrics_collector: Optional[MetricsCollector] = None


def get_metrics_collector() -> MetricsCollector:
    """Get or create the global metrics collector"""
    global _metrics_collector
    if _metrics_collector is None:
        _metrics_collector = MetricsCollector()
    return _metrics_collector


# Convenience functions

def increment_counter(name: str, labels: Optional[Dict[str, str]] = None, value: float = 1) -> None:
    """
    Increment a counter metric

    Args:
        name: Metric name
        labels: Label values
        value: Increment value
        :rtype: None
    """
    collector = get_metrics_collector()
    metric = collector.get_metric(name)

    if metric and hasattr(metric, 'labels'):
        if labels:
            metric.labels(**labels).inc(value)
        else:
            metric.inc(value)


def set_gauge(name: str, value: float, labels: Optional[Dict[str, str]] = None) -> None:
    """
    Set a gauge metric value

    Args:
        name: Metric name
        value: Gauge value
        labels: Label values
    """
    collector = get_metrics_collector()
    metric = collector.get_metric(name)

    if metric and hasattr(metric, 'labels'):
        if labels:
            metric.labels(**labels).set(value)
        else:
            metric.set(value)


def observe_histogram(name: str, value: float, labels: Optional[Dict[str, str]] = None) -> None:
    """
    Observe a histogram metric

    Args:
        name: Metric name
        value: Observation value
        labels: Label values
    """
    collector = get_metrics_collector()
    metric = collector.get_metric(name)

    if metric and hasattr(metric, 'labels'):
        if labels:
            metric.labels(**labels).observe(value)
        else:
            metric.observe(value)


def track_request(method: str, endpoint: str, status: int):
    """
    Track an HTTP request

    Args:
        method: HTTP method
        endpoint: Request endpoint
        status: HTTP status code
    """
    increment_counter(
        'http_requests_total',
        labels={'method': method, 'endpoint': endpoint, 'status': str(status)}
    )


def track_latency(operation: str, duration_seconds: float, labels: Optional[Dict[str, str]] = None):
    """
    Track operation latency

    Args:
        operation: Operation name
        duration_seconds: Duration in seconds
        labels: Additional labels
    """
    metric_labels = {'operation': operation}
    if labels:
        metric_labels.update(labels)

    observe_histogram('operation_duration_seconds', duration_seconds, metric_labels)


def track_error(error_type: str, component: str):
    """
    Track an error occurrence

    Args:
        error_type: Type of error
        component: Component where error occurred
    """
    increment_counter(
        'errors_total',
        labels={'error_type': error_type, 'component': component}
    )


def track_packet_processing(protocol: str, duration_ms: float, status: str = 'success'):
    """Track packet processing metrics"""
    increment_counter(
        'packets_processed_total',
        labels={'protocol': protocol, 'status': status}
    )
    observe_histogram(
        'packet_processing_duration_seconds',
        duration_ms / 1000,
        labels={'protocol': protocol}
    )


def track_anomaly_detection(severity: str, anomaly_type: str):
    """Track anomaly detection"""
    increment_counter(
        'anomalies_detected_total',
        labels={'severity': severity, 'type': anomaly_type}
    )


def track_ml_prediction(model_name: str, prediction: str, inference_time_ms: float):
    """Track ML model predictions"""
    increment_counter(
        'ml_predictions_total',
        labels={'model_name': model_name, 'prediction': prediction}
    )
    observe_histogram(
        'ml_inference_duration_seconds',
        inference_time_ms / 1000,
        labels={'model_name': model_name}
    )


# Decorators for automatic metrics tracking

def track_time(metric_name: str = 'operation_duration_seconds', labels: Optional[Dict[str, str]] = None):
    """
    Decorator to track function execution time

    Args:
        metric_name: Name of the histogram metric
        labels: Labels for the metric
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            start_time = time.time()
            try:
                result = func(*args, **kwargs)
                return result
            finally:
                duration = time.time() - start_time
                metric_labels = labels or {}
                metric_labels['function'] = func.__name__
                observe_histogram(metric_name, duration, metric_labels)

        return wrapper
    return decorator


def count_calls(metric_name: str = 'function_calls_total', labels: Optional[Dict[str, str]] = None):
    """
    Decorator to count function calls

    Args:
        metric_name: Name of the counter metric
        labels: Labels for the metric
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            metric_labels = labels or {}
            metric_labels['function'] = func.__name__
            increment_counter(metric_name, metric_labels)
            return func(*args, **kwargs)

        return wrapper
    return decorator


def track_errors(metric_name: str = 'function_errors_total', labels: Optional[Dict[str, str]] = None):
    """
    Decorator to track function errors

    Args:
        metric_name: Name of the counter metric
        labels: Labels for the metric
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except Exception as e:
                metric_labels = labels or {}
                metric_labels.update({
                    'function': func.__name__,
                    'error_type': type(e).__name__
                })
                increment_counter(metric_name, metric_labels)
                raise

        return wrapper
    return decorator


class MetricsContext:
    """Context manager for tracking metrics"""

    def __init__(self, operation: str, labels: Optional[Dict[str, str]] = None):
        self.operation = operation
        self.labels = labels or {}
        self.start_time = None

    def __enter__(self):
        self.start_time = time.time()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        duration = time.time() - self.start_time

        if exc_type is None:
            # Success
            self.labels['status'] = 'success'
            observe_histogram(
                'operation_duration_seconds',
                duration,
                {**self.labels, 'operation': self.operation}
            )
        else:
            # Failure
            self.labels['status'] = 'failed'
            self.labels['error_type'] = exc_type.__name__
            increment_counter(
                'operation_errors_total',
                {**self.labels, 'operation': self.operation}
            )

        return False  # Don't suppress exceptions


# System metrics collection

def collect_system_metrics():
    """Collect and update system-level metrics"""
    try:
        import psutil

        # CPU usage
        cpu_percent = psutil.cpu_percent(interval=1)
        set_gauge('system_cpu_usage', cpu_percent)

        # Memory usage
        memory = psutil.virtual_memory()
        set_gauge('system_memory_usage', memory.used)

        # Disk usage
        disk = psutil.disk_usage('/')
        set_gauge('system_disk_usage', disk.used)

        logger.debug(
            "System metrics collected",
            extra={
                'cpu_percent': cpu_percent,
                'memory_used_mb': memory.used / (1024 * 1024),
                'disk_used_gb': disk.used / (1024 * 1024 * 1024)
            }
        )

    except ImportError:
        logger.warning("psutil not installed, system metrics unavailable")
    except Exception as e:
        logger.error(f"Failed to collect system metrics: {str(e)}")


if __name__ == "__main__":
    # Test metrics collection
    print("Testing metrics collection...")

    collector = get_metrics_collector()

    # Test counter
    increment_counter('http_requests_total', {'method': 'GET', 'endpoint': '/test', 'status': '200'})
    print("✅ Counter incremented")

    # Test gauge
    set_gauge('system_cpu_usage', 45.5)
    print("✅ Gauge set")

    # Test histogram
    observe_histogram('http_request_duration_seconds', 0.123, {'method': 'POST', 'endpoint': '/api'})
    print("✅ Histogram observed")

    # Test decorated function
    @track_time(metric_name='test_function_duration', labels={'component': 'test'})
    @count_calls(metric_name='test_function_calls', labels={'component': 'test'})
    def test_function():
        time.sleep(0.1)
        return "test"

    test_function()
    print("✅ Decorated function tracked")

    # Test context manager
    with MetricsContext('test_operation', {'component': 'test'}):
        time.sleep(0.05)
    print("✅ Context manager tracked")

    # Export metrics
    metrics_output = collector.export_metrics()
    print(f"✅ Metrics exported ({len(metrics_output)} bytes)")

    print("✅ Metrics collection test completed")






