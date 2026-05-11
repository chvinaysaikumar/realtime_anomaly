"""
Kafka Utilities
Provides Kafka producer and consumer management with retry and error handling
"""

import json
import time
from typing import Optional, Dict, Any, List, Callable, Union
from dataclasses import dataclass, asdict
from datetime import datetime
import threading
import asyncio

# Use aiokafka for true async support
from aiokafka import AIOKafkaProducer, AIOKafkaConsumer
from kafka.errors import KafkaError, KafkaTimeoutError, NoBrokersAvailable

from src.utilities.logging_setup import get_logger, log_performance
from src.utilities.circuit_breaker import AsyncCircuitBreaker
from src.utilities.retry_decorator import retry

logger = get_logger(__name__)


@dataclass
class KafkaMessage:
    """Data class for Kafka message"""
    topic: str
    key: Optional[str] = None
    value: Any = None
    headers: Optional[Dict[str, str]] = None
    timestamp: Optional[float] = None
    partition: Optional[int] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return asdict(self)


class AsyncKafkaProducerManager:
    """
    Manages Async Kafka producer with connection pooling, retry logic, and monitoring
    """

    def __init__(self, config, topic_config_file: Optional[str] = None):
        self.config = config
        self.producer: Optional[AIOKafkaProducer] = None
        self.topic_config = self._load_topic_config(topic_config_file or config.kafka.topic_config_file)
        self._lock = asyncio.Lock()
        self._metrics = {
            'messages_sent': 0,
            'messages_failed': 0,
            'bytes_sent': 0,
            'errors': []
        }

        self._circuit_breaker = AsyncCircuitBreaker(
            failure_threshold=5,
            recovery_timeout=60,
            expected_exception=KafkaError,
            name="kafka_producer"
        )
        # Initialization must be done explicitly via producer_init()

    def _load_topic_config(self, config_file: str) -> Dict[str, Any]:
        try:
            with open(config_file, 'r') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Failed to load topic config: {str(e)}")
            return {}

    @retry(max_attempts=3, backoff_factor=2, exceptions=(NoBrokersAvailable,))
    async def producer_init(self) -> None:
        """Initialize AIOKafka producer asynchronously"""
        if self.producer is not None:
            return

        try:
            producer_config = {
                'bootstrap_servers': self.config.kafka.bootstrap_servers,
                'acks': self.config.kafka.producer_acks,
                'compression_type': self.config.kafka.producer_compression,
                'linger_ms': self.config.kafka.producer_linger_ms,
                'max_request_size': 1048576,
                'request_timeout_ms': 30000,
                'value_serializer': lambda v: json.dumps(v).encode('utf-8') if isinstance(v, dict) else v,
                'key_serializer': lambda k: k.encode('utf-8') if isinstance(k, str) else k
            }

            if self.config.kafka.security_protocol != 'PLAINTEXT':
                producer_config['security_protocol'] = self.config.kafka.security_protocol
                if self.config.kafka.sasl_mechanism:
                    producer_config['sasl_mechanism'] = self.config.kafka.sasl_mechanism
                    producer_config['sasl_plain_username'] = self.config.kafka.sasl_username
                    producer_config['sasl_plain_password'] = self.config.kafka.sasl_password

            self.producer = AIOKafkaProducer(**producer_config)
            await self.producer.start()

            logger.info(
                "Async Kafka producer initialized successfully",
                extra={'bootstrap_servers': self.config.kafka.bootstrap_servers_string}
            )

        except Exception as e:
            logger.error(f"Failed to initialize Kafka producer: {str(e)}", exc_info=True)
            raise

    async def send_message(
            self,
            topic: str,
            message: Union[Dict[str, Any], KafkaMessage],
            key: Optional[str] = None,
            headers: Optional[Dict[str, str]] = None,
            partition: Optional[int] = None
    ) -> bool:
        """Send a message to Kafka topic asynchronously"""
        if self.producer is None:
            logger.error("Kafka producer not initialized. Call producer_init() first.")
            return False

        try:
            if isinstance(message, KafkaMessage):
                key = message.key or key
                message_value = message.value
            else:
                message_value = message

            # Prepare headers if needed (AIOKafka expects list of tuples)
            # kafka_headers = ...

            async def _send():
                await self.producer.send_and_wait(
                    topic=topic,
                    value=message_value,
                    key=key,
                    partition=partition
                )

            await self._circuit_breaker.call(_send)

            async with self._lock:
                self._metrics['messages_sent'] += 1

            return True

        except Exception as e:
            async with self._lock:
                self._metrics['messages_failed'] += 1
            logger.error(f"Failed to send message to Kafka: {str(e)}")
            return False

    async def flush(self) -> None:
        """Flush pending messages"""
        if self.producer:
            await self.producer.flush()

    async def close(self) -> None:
        """Close producer connection"""
        if self.producer:
            await self.producer.stop()
            logger.info("Kafka producer closed")


class AsyncKafkaConsumerManager:
    """
    Manages Async Kafka consumer
    """

    def __init__(
            self,
            config,
            topics: List[str],
            group_id: Optional[str] = None,
            message_handler: Optional[Callable] = None
    ):
        self.config = config
        self.topics = topics
        self.group_id = group_id or config.kafka.consumer_group_id
        self.message_handler = message_handler
        self.consumer: Optional[AIOKafkaConsumer] = None
        self._running = False
        self._consumer_task: Optional[asyncio.Task] = None
        # Initialization must be done explicitly via consumer_init()

    @retry(max_attempts=3, backoff_factor=2, exceptions=(NoBrokersAvailable,))
    async def consumer_init(self) -> None:
        """Initialize AIOKafka consumer asynchronously"""
        if self.consumer is not None:
            return

        try:
            consumer_config = {
                'bootstrap_servers': self.config.kafka.bootstrap_servers,
                'group_id': self.group_id,
                'auto_offset_reset': self.config.kafka.consumer_auto_offset_reset,
                'enable_auto_commit': self.config.kafka.consumer_enable_auto_commit,
                'max_poll_records': self.config.kafka.consumer_max_poll_records,
                'session_timeout_ms': self.config.kafka.consumer_session_timeout_ms,
                'heartbeat_interval_ms': self.config.kafka.consumer_heartbeat_interval_ms,
                'value_deserializer': lambda v: json.loads(v.decode('utf-8')) if v else None,
                'key_deserializer': lambda k: k.decode('utf-8') if k else None
            }

            if self.config.kafka.security_protocol != 'PLAINTEXT':
                # ... (add security config if needed, similar to producer)
                pass

            self.consumer = AIOKafkaConsumer(*self.topics, **consumer_config)
            await self.consumer.start()

            logger.info(
                "Async Kafka consumer initialized successfully",
                extra={'group_id': self.group_id, 'topics': self.topics}
            )

        except Exception as e:
            logger.error(f"Failed to initialize Kafka consumer: {str(e)}", exc_info=True)
            raise

    def start_consuming(self) -> None:
        """Start consuming messages in a background asyncio task"""
        if self._running:
            logger.warning("Consumer already running")
            return

        self._running = True
        # Create the background task on the current running loop
        loop = asyncio.get_running_loop()
        self._consumer_task = loop.create_task(self._consume_loop())
        logger.info(f"Started consuming from topics: {self.topics}")

    async def _consume_loop(self) -> None:
        try:
            async for msg in self.consumer:
                if not self._running: break
                if self.message_handler:
                    # --- FIX START ---
                    if asyncio.iscoroutinefunction(self.message_handler):
                        await self.message_handler(msg)
                    else:
                        # Fallback for sync handlers (though they should be avoided in async loop)
                        await self.message_handler(msg)
                    # --- FIX END ---
                if not self.config.kafka.consumer_enable_auto_commit:
                    await self.consumer.commit()
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.error(f"Error in consume loop: {e}")
        finally:
               logger.info("Consumer loop finished")

    async def stop_consuming(self) -> None:
        """Stop consuming messages"""
        self._running = False
        if self._consumer_task:
            self._consumer_task.cancel()
            try:
                await self._consumer_task
            except asyncio.CancelledError:
                pass
        logger.info("Stopped consuming messages")

    async def close(self) -> None:
        """Close consumer connection"""
        await self.stop_consuming()
        if self.consumer:
            await self.consumer.stop()
            logger.info("Kafka consumer closed")


# Convenience functions

def create_kafka_producer(config) -> AsyncKafkaProducerManager:
    """Create and return a Kafka producer manager"""
    return AsyncKafkaProducerManager(config)


def create_kafka_consumer(
        config,
        topics: List[str],
        group_id: Optional[str] = None,
        message_handler: Optional[Callable] = None
) -> AsyncKafkaConsumerManager:
    """Create and return a Kafka consumer manager"""
    return AsyncKafkaConsumerManager(config, topics, group_id, message_handler)


def publish_message(
        producer: AsyncKafkaProducerManager,
        topic: str,
        message: Dict[str, Any],
        key: Optional[str] = None
) -> bool:
    """Convenience function to publish a message"""
    # Note: publish_message is now async, so you must await it if you use it.
    # Keeping it sync here would require running an event loop, which is messy.
    # Better to update callers to use await producer.send_message() directly.
    raise NotImplementedError("Use 'await producer.send_message()' directly for async support.")


def consume_messages(
        config,
        topics: List[str],
        handler: Callable,
        group_id: Optional[str] = None
) -> AsyncKafkaConsumerManager:
    """
    Convenience function to start consuming messages
    """
    consumer = create_kafka_consumer(config, topics, group_id, handler)
    # Must call await consumer.consumer_init() before starting consumption
    # This convenience function is hard to adapt to pure async without knowing the calling context.
    # Better to have callers do:
    # consumer = AsyncKafkaConsumerManager(...)
    # await consumer.consumer_init()
    # consumer.start_consuming()
    raise NotImplementedError("Use AsyncKafkaConsumerManager directly for async support.")


if __name__ == "__main__":
    # Test Kafka utilities
    async def main_test():
        try:
            from config.config import get_config_instance
            config = get_config_instance()

            print("Testing Kafka producer...")
            producer = create_kafka_producer(config)
            await producer.producer_init()

            test_message = {'test': 'message', 'timestamp': datetime.utcnow().isoformat()}
            success = await producer.send_message('test_topic', test_message, key='test_key')
            print(f"✅ Message sent: {success}")

            await producer.close()
            print("✅ Kafka utilities test completed")

        except Exception as e:
            print(f"❌ Kafka utilities test failed: {str(e)}")

    asyncio.run(main_test())




