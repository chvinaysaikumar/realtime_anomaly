import os
import json
from pathlib import Path
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field
from enum import Enum
import yaml


class Environment(str, Enum):
    """Supported deployment environments"""
    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"
    TESTING = "testing"


@dataclass
class DatabaseConfig:
    """PostgreSQL Database Configuration"""
    host: str = "localhost"
    port: int = 5432
    database: str = "realtime_anomaly_db"
    username: str = "postgres"
    password: Optional[str] = None
    pool_size: int = 20
    max_overflow: int = 10
    pool_timeout: int = 30
    pool_recycle: int = 3600
    echo: bool = False

    @property
    def connection_string(self) -> str:
        """Generate PostgreSQL connection string"""
        if self.password:
            return f"postgresql://{self.username}:{self.password}@{self.host}:{self.port}/{self.database}"
        return f"postgresql://{self.username}@{self.host}:{self.port}/{self.database}"

    @property
    def async_connection_string(self) -> str:
        """Generate async PostgreSQL connection string"""
        if self.password:
            return f"postgresql+asyncpg://{self.username}:{self.password}@{self.host}:{self.port}/{self.database}"
        return f"postgresql+asyncpg://{self.username}@{self.host}:{self.port}/{self.database}"

    def validate(self) -> None:
        """Validate database configuration"""
        if not self.host:
            raise ValueError("Database host cannot be empty")
        if not 1 <= self.port <= 65535:
            raise ValueError(f"Invalid database port: {self.port}")
        if not self.database:
            raise ValueError("Database name cannot be empty")
        if not self.username:
            raise ValueError("Database username cannot be empty")

@dataclass
class KafkaConfig:
    """Apache Kafka Configuration"""
    bootstrap_servers: List[str]
    security_protocol: str = "PLAINTEXT"
    sasl_mechanism: Optional[str] = None
    sasl_username: Optional[str] = None
    sasl_password: Optional[str] = None

    # Producer settings
    producer_acks: str = "all"
    producer_retries: int = 3
    producer_compression: str = "snappy"
    producer_batch_size: int = 16384
    producer_linger_ms: int = 10
    producer_buffer_memory: int = 33554432

    # Consumer settings
    consumer_group_id: str = "anomaly_detection_group"
    consumer_auto_offset_reset: str = "earliest"
    consumer_enable_auto_commit: bool = False
    consumer_max_poll_records: int = 500
    consumer_session_timeout_ms: int = 30000
    consumer_heartbeat_interval_ms: int = 10000

    # Topic settings
    topic_config_file: str = "config/kafka_topics.json"

    @property
    def bootstrap_servers_string(self) -> str:
        """Convert bootstrap servers list to comma-separated string"""
        return ",".join(self.bootstrap_servers)

    def validate(self) -> None:
        """Validate Kafka configuration"""
        if not self.bootstrap_servers:
            raise ValueError("Kafka bootstrap servers cannot be empty")
        if self.security_protocol not in ["PLAINTEXT", "SSL", "SASL_PLAINTEXT", "SASL_SSL"]:
            raise ValueError(f"Invalid security protocol: {self.security_protocol}")
        if self.security_protocol.startswith("SASL") and not self.sasl_mechanism:
            raise ValueError("SASL mechanism required for SASL security protocol")


@dataclass
class RedisConfig:
    """Redis Configuration for State Management & Caching"""
    host: str = "localhost"
    port: int = 6379
    db: int = 0
    password: Optional[str] = None
    socket_timeout: int = 5
    socket_connect_timeout: int = 5
    socket_keepalive: bool = True
    connection_pool_max_connections: int = 50


    # DFA State Management
    dfa_state_ttl: int = 3600  # 1 hour
    dfa_state_prefix: str = "dfa:state:"

    # Feature Store
    feature_cache_ttl: int = 300  # 5 minutes
    feature_cache_prefix: str = "feature:cache:"

    # Rate Limiting
    rate_limit_ttl: int = 60
    rate_limit_prefix: str = "ratelimit:"

    @property
    def connection_string(self) -> str:
        """Generate Redis connection string"""
        if self.password:
            return f"redis://:{self.password}@{self.host}:{self.port}/{self.db}"
        return f"redis://{self.host}:{self.port}/{self.db}"

    def validate(self) -> None:
        """Validate Redis configuration"""
        if not self.host:
            raise ValueError("Redis host cannot be empty")
        if not 1 <= self.port <= 65535:
            raise ValueError(f"Invalid Redis port: {self.port}")
        if not 0 <= self.db <= 15:
            raise ValueError(f"Invalid Redis database number: {self.db}")


@dataclass
class SecurityConfig:
    """Security & Authentication Configuration"""
    # JWT Settings
    jwt_secret_key: str
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 30
    jwt_refresh_token_expire_days: int = 7

    # TLS/SSL Settings
    tls_enabled: bool = False
    tls_cert_file: Optional[str] = None
    tls_key_file: Optional[str] = None
    tls_ca_file: Optional[str] = None

    # API Security
    api_key_header: str = "X-API-Key"
    api_keys: List[str] = field(default_factory=list)
    cors_origins: List[str] = field(default_factory=lambda: ["*"])
    cors_allow_credentials: bool = True
    cors_allow_methods: List[str] = field(default_factory=lambda: ["*"])
    cors_allow_headers: List[str] = field(default_factory=lambda: ["*"])

    # Rate Limiting
    rate_limit_enabled: bool = True
    rate_limit_per_minute: int = 60
    rate_limit_per_hour: int = 1000

    # Password Requirements
    min_password_length: int = 12
    require_special_chars: bool = True
    require_numbers: bool = True
    require_uppercase: bool = True

    def validate(self) -> None:
        """Validate security configuration"""
        if not self.jwt_secret_key or len(self.jwt_secret_key) < 32:
            raise ValueError("JWT secret key must be at least 32 characters")
        if self.tls_enabled:
            if not self.tls_cert_file or not self.tls_key_file:
                raise ValueError("TLS cert and key files required when TLS is enabled")
            if not Path(self.tls_cert_file).exists():
                raise FileNotFoundError(f"TLS cert file not found: {self.tls_cert_file}")
            if not Path(self.tls_key_file).exists():
                raise FileNotFoundError(f"TLS key file not found: {self.tls_key_file}")


@dataclass
class MonitoringConfig:
    """Monitoring & Observability Configuration"""
    # Prometheus
    prometheus_enabled: bool = True
    prometheus_port: int = 9090
    prometheus_path: str = "/metrics"

    # Grafana
    grafana_enabled: bool = True
    grafana_port: int = 3000

    # Logging
    log_level: str = "INFO"
    log_format: str = "json"
    log_file: Optional[str] = None
    log_max_bytes: int = 10485760  # 10MB
    log_backup_count: int = 5

    # Alerting
    alertmanager_enabled: bool = True
    alertmanager_url: Optional[str] = None
    alert_email_enabled: bool = False
    alert_email_from: Optional[str] = None
    alert_email_to: List[str] = field(default_factory=list)
    alert_smtp_host: Optional[str] = None
    alert_smtp_port: int = 587

    # Metrics
    metrics_collection_interval: int = 15  # seconds
    metrics_retention_days: int = 30

    def validate(self) -> None:
        """Validate monitoring configuration"""
        if self.log_level not in ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]:
            raise ValueError(f"Invalid log level: {self.log_level}")
        if self.alert_email_enabled:
            if not self.alert_smtp_host:
                raise ValueError("SMTP host required when email alerting is enabled")
            if not self.alert_email_from or not self.alert_email_to:
                raise ValueError("Email from/to addresses required when email alerting is enabled")


@dataclass
class CaptureConfig:
    """Packet Capture Agent (PCA) Configuration"""
    interface: str = "any"
    filter: str = "ip"  # BPF filter
    snaplen: int = 65535  # Max bytes to capture per packet
    promisc: bool = True  # Promiscuous mode


@dataclass
class Config:
    """Master Configuration Class"""

    # -----------------------------------------------------
    # 1. NON-DEFAULT ARGUMENTS (REQUIRED SUB-CONFIGS) MUST COME FIRST
    # -----------------------------------------------------
    database: DatabaseConfig
    kafka: KafkaConfig
    redis: RedisConfig
    security: SecurityConfig
    monitoring: MonitoringConfig
    capture: CaptureConfig

    # -----------------------------------------------------
    # 2. DEFAULT ARGUMENTS (ALL OTHER FIELDS) COME AFTER
    # -----------------------------------------------------
    # Environment
    environment: Environment
    debug: bool = False

    # Application
    app_name: str = "RealTime_Anomaly_Detection"
    app_version: str = "1.0.0"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    api_workers: int = 4

    # Model Configuration
    model_path: str = "src/models/pretrained"
    model_inference_timeout: int = 5  # seconds
    model_batch_size: int = 32
    active_models: str = "isolation_forest"

    # DFA Configuration
    dfa_rules_file: str = "config/dfa_rules.json"
    dfa_max_state_age: int = 3600  # seconds

    # Performance Settings
    max_packet_queue_size: int = 10000
    packet_processing_batch_size: int = 100
    alert_buffer_size: int = 1000

    # Feature Engineering
    feature_window_size: int = 60  # seconds
    feature_extraction_interval: int = 5  # seconds

    def validate_all(self) -> None:
        """Validate all configuration components"""
        try:
            self.database.validate()
            self.kafka.validate()
            self.redis.validate()
            self.security.validate()
            self.monitoring.validate()

            if not Path(self.model_path).exists():
                raise FileNotFoundError(f"Model path not found: {self.model_path}")
            if not Path(self.dfa_rules_file).exists():
                raise FileNotFoundError(f"DFA rules file not found: {self.dfa_rules_file}")

            # --- FIXED: Removed emoji to prevent Windows encoding errors ---
            print(f"Configuration validation successful for environment: {self.environment.value}")
        except Exception as e:
            # --- FIXED: Removed emoji here too ---
            print(f"Configuration validation failed: {str(e)}")
            raise

    def to_dict(self) -> Dict[str, Any]:
        """Convert configuration to dictionary"""
        return {
            'environment': self.environment.value,
            'app_name': self.app_name,
            'database': {'host': self.database.host, 'port': self.database.port},
            'kafka': {'bootstrap_servers': self.kafka.bootstrap_servers},
            'redis': {'host': self.redis.host, 'port': self.redis.port}
        }


def load_env_file(env_file: str = ".env") -> Dict[str, str]:
    """Load environment variables from .env file"""
    env_vars = {}
    env_path = Path(env_file)
    if not env_path.exists():
        return env_vars
    with open(env_path, 'r') as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                key, value = line.split('=', 1)
                env_vars[key.strip()] = value.strip().strip('"\'')
    return env_vars


def get_config(env: Optional[str] = None) -> Config:
    """Load and return configuration based on environment"""
    if env is None:
        env = os.getenv('ENVIRONMENT', 'development')
    try:
        environment = Environment(env.lower())
    except ValueError:
        raise ValueError(f"Invalid environment: {env}")

    base_env_vars = load_env_file(".env.development")
    env_vars = {}
    if environment != Environment.DEVELOPMENT:
        env_file = f".env.{environment.value}"
        if Path(env_file).exists():
            env_vars = load_env_file(env_file)

    merged_vars = {**base_env_vars, **env_vars}
    merged_vars.update(os.environ)

    def getenv(key: str, default: Any = None, required: bool = False, cast_type: type = str) -> Any:
        value = merged_vars.get(key, default)
        if required and value is None:
            raise ValueError(f"Required environment variable not set: {key}")
        if value is None: return None

        if cast_type == bool:
            if isinstance(value, bool): return value
            return str(value).lower() in ('true', '1', 'yes', 'on')
        elif cast_type == int:
            return int(value)
        elif cast_type == list:
            if isinstance(value, list): return value
            return [item.strip() for item in str(value).split(',') if item.strip()]
        return str(value)

    return Config(
        environment=environment,
        debug=getenv('DEBUG', False, cast_type=bool),
        app_name=getenv('APP_NAME', 'RealTime_Anomaly_Detection'),
        app_version=getenv('APP_VERSION', '1.0.0'),
        api_host=getenv('API_HOST', '0.0.0.0'),
        api_port=getenv('API_PORT', 8000, cast_type=int),
        api_workers=getenv('API_WORKERS', 1, cast_type=int),
        database=DatabaseConfig(
            host=getenv('DB_HOST', 'localhost', required=True),
            port=getenv('DB_PORT', 5432, cast_type=int),
            database=getenv('DB_NAME', 'realtime_anomaly_db', required=True),
            username=getenv('DB_USER', 'postgres', required=True),
            password=getenv('DB_PASSWORD', required=True),
            pool_size=getenv('DB_POOL_SIZE', 20, cast_type=int),
            max_overflow=getenv('DB_MAX_OVERFLOW', 10, cast_type=int),
            pool_timeout=getenv('DB_POOL_TIMEOUT', 30, cast_type=int),
            pool_recycle=getenv('DB_POOL_RECYCLE', 3600, cast_type=int),
            echo=getenv('DB_ECHO', False, cast_type=bool)
        ),
        kafka=KafkaConfig(
            bootstrap_servers=getenv('KAFKA_BOOTSTRAP_SERVERS', 'localhost:9092', required=True, cast_type=list),
            security_protocol=getenv('KAFKA_SECURITY_PROTOCOL', 'PLAINTEXT'),
            sasl_mechanism=getenv('KAFKA_SASL_MECHANISM'),
            sasl_username=getenv('KAFKA_SASL_USERNAME'),
            sasl_password=getenv('KAFKA_SASL_PASSWORD'),
            producer_acks=getenv('KAFKA_PRODUCER_ACKS', 'all'),
            producer_retries=getenv('KAFKA_PRODUCER_RETRIES', 3, cast_type=int),
            consumer_group_id=getenv('KAFKA_CONSUMER_GROUP', 'anomaly_detection_group')
        ),
        redis=RedisConfig(
            host=getenv('REDIS_HOST', 'localhost', required=True),
            port=getenv('REDIS_PORT', 6379, cast_type=int),
            db=getenv('REDIS_DB', 0, cast_type=int),
            password=getenv('REDIS_PASSWORD'),
            socket_timeout=getenv('REDIS_SOCKET_TIMEOUT', 5, cast_type=int),
            connection_pool_max_connections=getenv('REDIS_MAX_CONNECTIONS', 50, cast_type=int)
        ),
        security=SecurityConfig(
            jwt_secret_key=getenv('JWT_SECRET_KEY', required=True),
            jwt_algorithm=getenv('JWT_ALGORITHM', 'HS256'),
            jwt_access_token_expire_minutes=getenv('JWT_ACCESS_TOKEN_EXPIRE', 30, cast_type=int),
            tls_enabled=getenv('TLS_ENABLED', False, cast_type=bool),
            tls_cert_file=getenv('TLS_CERT_FILE'),
            tls_key_file=getenv('TLS_KEY_FILE'),
            tls_ca_file=getenv('TLS_CA_FILE'),
            api_keys=getenv('API_KEYS', [], cast_type=list),
            cors_origins=getenv('CORS_ORIGINS', ['*'], cast_type=list),
            rate_limit_enabled=getenv('RATE_LIMIT_ENABLED', True, cast_type=bool),
            rate_limit_per_minute=getenv('RATE_LIMIT_PER_MINUTE', 60, cast_type=int)
        ),
        monitoring=MonitoringConfig(
            prometheus_enabled=getenv('PROMETHEUS_ENABLED', True, cast_type=bool),
            prometheus_port=getenv('PROMETHEUS_PORT', 9090, cast_type=int),
            log_level=getenv('LOG_LEVEL', 'INFO'),
            log_format=getenv('LOG_FORMAT', 'json'),
            log_file=getenv('LOG_FILE'),
            alertmanager_enabled=getenv('ALERTMANAGER_ENABLED', True, cast_type=bool),
            alert_email_enabled=getenv('ALERT_EMAIL_ENABLED', False, cast_type=bool),
            alert_email_from=getenv('ALERT_EMAIL_FROM'),
            alert_email_to=getenv('ALERT_EMAIL_TO', [], cast_type=list)
        ),
        capture=CaptureConfig(
            interface=getenv('CAPTURE_INTERFACE', 'any'),
            filter=getenv('CAPTURE_FILTER', 'ip'),
            snaplen=getenv('CAPTURE_SNAPLEN', 65535, cast_type=int),
            promisc=getenv('CAPTURE_PROMISC', True, cast_type=bool)
        ),
        model_path=getenv('MODEL_PATH', 'src/models/pretrained'),
        dfa_rules_file=getenv('DFA_RULES_FILE', 'config/dfa_rules.json'),
        active_models=getenv('ACTIVE_MODELS', 'isolation_forest'),
        max_packet_queue_size=getenv('MAX_PACKET_QUEUE_SIZE', 10000, cast_type=int),
        packet_processing_batch_size=getenv('PACKET_PROCESSING_BATCH_SIZE', 100, cast_type=int),
        alert_buffer_size=getenv('ALERT_BUFFER_SIZE', 1000, cast_type=int),
        feature_window_size=getenv('FEATURE_WINDOW_SIZE', 60, cast_type=int),
        feature_extraction_interval=getenv('FEATURE_EXTRACTION_INTERVAL', 5, cast_type=int)
    )


_config_instance: Optional[Config] = None

def get_config_instance() -> Config:
    global _config_instance
    if _config_instance is None:
        _config_instance = get_config()
    return _config_instance

if __name__ == "__main__":
    try:
        config = get_config()
        # --- FIXED: Removed emojis here too just in case ---
        print(f"Configuration loaded successfully")
        print(f"Environment: {config.environment.value}")
    except Exception as e:
        print(f"Configuration loading failed: {str(e)}")
        raise


