"""
Logging Setup and Utilities
Provides structured logging with filtering and formatting capabilities
"""

import logging
import logging.config
import re
import time
import json
from pathlib import Path
from typing import Dict, Any, Optional, List
from functools import wraps
from datetime import datetime
import yaml


class SensitiveDataFilter(logging.Filter):
    """
    Filter to mask sensitive data in log messages
    """

    def __init__(self, patterns: Optional[List[str]] = None):
        super().__init__()
        self.patterns = patterns or [
            'password', 'token', 'api_key', 'secret',
            'credentials', 'authorization', 'jwt'
        ]
        # Compile regex patterns for performance
        self.regex_patterns = [
            re.compile(rf'({pattern}["\']?\s*[:=]\s*["\']?)([^"\'\s]+)', re.IGNORECASE)
            for pattern in self.patterns
        ]

    def filter(self, record: logging.LogRecord) -> bool:
        """
        Mask sensitive data in log message
        """
        if isinstance(record.msg, str):
            for pattern in self.regex_patterns:
                record.msg = pattern.sub(r'\1***REDACTED***', record.msg)

        # Also filter in args
        if record.args:
            if isinstance(record.args, dict):
                record.args = self._mask_dict(record.args)
            elif isinstance(record.args, (list, tuple)):
                record.args = tuple(
                    self._mask_dict(arg) if isinstance(arg, dict) else arg
                    for arg in record.args
                )

        return True

    def _mask_dict(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Recursively mask sensitive data in dictionaries"""
        masked = {}
        for key, value in data.items():
            if any(pattern.lower() in key.lower() for pattern in self.patterns):
                masked[key] = '***REDACTED***'
            elif isinstance(value, dict):
                masked[key] = self._mask_dict(value)
            elif isinstance(value, (list, tuple)):
                masked[key] = [
                    self._mask_dict(item) if isinstance(item, dict) else item
                    for item in value
                ]
            else:
                masked[key] = value
        return masked


class RateLimitFilter(logging.Filter):
    """
    Filter to rate limit log messages
    """

    def __init__(self, rate: int = 10, per: int = 1, burst: int = 5):
        """
        Initialize rate limiter

        Args:
            rate: Maximum number of messages per time window
            per: Time window in seconds
            burst: Burst allowance
        """
        super().__init__()
        self.rate = rate
        self.per = per
        self.burst = burst
        self.allowance = rate
        self.last_check = time.time()
        self.message_counts: Dict[str, int] = {}

    def filter(self, record: logging.LogRecord) -> bool:
        """
        Apply rate limiting
        """
        current = time.time()
        time_passed = current - self.last_check
        self.last_check = current

        # Replenish allowance
        self.allowance += time_passed * (self.rate / self.per)
        if self.allowance > self.rate + self.burst:
            self.allowance = self.rate + self.burst

        # Check if message should be logged
        if self.allowance < 1.0:
            return False

        self.allowance -= 1.0
        return True


class PerformanceLogger:
    """
    Context manager for performance logging
    """

    def __init__(self, logger: logging.Logger, operation: str, threshold_ms: float = 100):
        self.logger = logger
        self.operation = operation
        self.threshold_ms = threshold_ms
        self.start_time = None

    def __enter__(self):
        self.start_time = time.time()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        duration_ms = (time.time() - self.start_time) * 1000

        log_data = {
            'operation': self.operation,
            'duration_ms': round(duration_ms, 2),
            'threshold_ms': self.threshold_ms,
            'timestamp': datetime.utcnow().isoformat()
        }

        if exc_type is not None:
            log_data['error'] = str(exc_val)
            log_data['error_type'] = exc_type.__name__
            self.logger.error(f"Performance: {self.operation} failed", extra=log_data)
        elif duration_ms > self.threshold_ms:
            log_data['slow_operation'] = True
            self.logger.warning(f"Performance: {self.operation} slow", extra=log_data)
        else:
            self.logger.debug(f"Performance: {self.operation} completed", extra=log_data)

        return False  # Don't suppress exceptions


def setup_logging(config_file: Optional[str] = None, environment: str = 'development') -> None:
    """
    Setup logging configuration from YAML file

    Args:
        config_file: Path to logging configuration YAML file
        environment: Environment name (development, staging, production)
    """
    if config_file is None:
        config_file = 'config/logging_config.yaml'

    config_path = Path(config_file)

    if not config_path.exists():
        # Fallback to basic configuration
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        logging.warning(f"Logging config file not found: {config_file}, using basic configuration")
        return

    try:
        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)

        # Create log directories if they don't exist
        for handler in config.get('handlers', {}).values():
            if 'filename' in handler:
                log_file = Path(handler['filename'])
                log_file.parent.mkdir(parents=True, exist_ok=True)

                # --- WINDOWS LOGGING FIX ---
                # This ensures the file is not opened with 'a' which can cause PermissionError
                # by forcing the class to the simple FileHandler or removing rotation properties.
                if 'class' in handler and 'RotatingFileHandler' in handler['class']:
                    # Change to simple FileHandler to avoid rotation conflicts
                    handler['class'] = 'logging.FileHandler'
                    handler.pop('maxBytes', None)
                    handler.pop('backupCount', None)
                    # Forcing mode to 'a' here is redundant if FileHandler is used, but safer
                    handler['mode'] = 'a'
                # --- END WINDOWS LOGGING FIX ---


        # Apply environment-specific settings
        if 'environments' in config and environment in config['environments']:
            env_config = config['environments'][environment]

            # Update root logger level
            if 'root_level' in env_config:
                config['root']['level'] = env_config['root_level']

            # Update handler levels
            if 'console_level' in env_config:
                for handler_name, handler in config['handlers'].items():
                    if 'console' in handler_name.lower():
                        handler['level'] = env_config['console_level']

            if 'file_level' in env_config:
                for handler_name, handler in config['handlers'].items():
                    if 'file' in handler_name.lower():
                        handler['level'] = env_config['file_level']

        # Load logging configuration
        logging.config.dictConfig(config)

        logger = logging.getLogger(__name__)
        logger.info(f"Logging configured successfully for environment: {environment}")

    except Exception as e:
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
        logging.error(f"Failed to load logging configuration: {str(e)}")


def get_logger(name: str) -> logging.Logger:
    """
    Get a logger instance with the specified name

    Args:
        name: Logger name (usually __name__)

    Returns:
        logging.Logger: Configured logger instance
    """
    return logging.getLogger(name)


def log_performance(threshold_ms: float = 100):
    """
    Decorator for logging function performance

    Args:
        threshold_ms: Threshold in milliseconds for slow operation warning
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            logger = get_logger(func.__module__)
            operation = f"{func.__module__}.{func.__name__}"

            with PerformanceLogger(logger, operation, threshold_ms):
                return func(*args, **kwargs)

        return wrapper
    return decorator


def log_security_event(event_type: str, severity: str = 'INFO'):
    """
    Decorator for logging security events

    Args:
        event_type: Type of security event
        severity: Log severity (INFO, WARNING, ERROR, CRITICAL)
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            logger = get_logger('security')

            security_data = {
                'event_type': event_type,
                'function': f"{func.__module__}.{func.__name__}",
                'timestamp': datetime.utcnow().isoformat()
            }

            try:
                result = func(*args, **kwargs)
                security_data['status'] = 'success'
                log_method = getattr(logger, severity.lower(), logger.info)
                log_method(f"Security event: {event_type}", extra=security_data)
                return result
            except Exception as e:
                security_data['status'] = 'failure'
                security_data['error'] = str(e)
                security_data['error_type'] = type(e).__name__
                logger.error(f"Security event failed: {event_type}", extra=security_data)
                raise

        return wrapper
    return decorator


class StructuredLogger:
    """
    Structured logging helper with JSON output
    """

    def __init__(self, name: str):
        self.logger = get_logger(name)

    def log(self, level: str, message: str, **kwargs):
        """
        Log a structured message

        Args:
            level: Log level (debug, info, warning, error, critical)
            message: Log message
            **kwargs: Additional structured data
        """
        log_method = getattr(self.logger, level.lower())

        structured_data = {
            'timestamp': datetime.utcnow().isoformat(),
            'message': message,
            **kwargs
        }

        log_method(json.dumps(structured_data))

    def debug(self, message: str, **kwargs):
        self.log('debug', message, **kwargs)

    def info(self, message: str, **kwargs):
        self.log('info', message, **kwargs)

    def warning(self, message: str, **kwargs):
        self.log('warning', message, **kwargs)

    def error(self, message: str, **kwargs):
        self.log('error', message, **kwargs)

    def critical(self, message: str, **kwargs):
        self.log('critical', message, **kwargs)


def log_function_call(logger: Optional[logging.Logger] = None):
    """
    Decorator to log function calls with arguments
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            nonlocal logger
            if logger is None:
                logger = get_logger(func.__module__)

            func_name = f"{func.__module__}.{func.__name__}"

            # Log function call
            logger.debug(
                f"Function called: {func_name}",
                extra={
                    'function': func_name,
                    'args_count': len(args),
                    'kwargs_keys': list(kwargs.keys())
                }
            )

            try:
                result = func(*args, **kwargs)
                logger.debug(f"Function completed: {func_name}")
                return result
            except Exception as e:
                logger.error(
                    f"Function failed: {func_name}",
                    extra={
                        'function': func_name,
                        'error': str(e),
                        'error_type': type(e).__name__
                    },
                    exc_info=True
                )
                raise

        return wrapper
    return decorator


# Initialize logging on module import
try:
    from config.config import get_config_instance
    config = get_config_instance()
    # The error 'encoding' happens here, removing the argument entirely
    setup_logging(environment=config.environment.value)
except Exception as e:
    # Fallback if config not available
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    logging.warning(f"Could not load config for logging setup: {str(e)}")


if __name__ == "__main__":
    # Test logging setup
    setup_logging()
    logger = get_logger(__name__)

    logger.debug("Debug message")
    logger.info("Info message")
    logger.warning("Warning message")
    logger.error("Error message")

    # Test structured logging
    structured = StructuredLogger(__name__)
    structured.info("Structured log test", user_id=123, action="test")

    # Test performance logging
    @log_performance(threshold_ms=10)
    def slow_function():
        time.sleep(0.05)

    slow_function()

    print("✅ Logging setup test completed")