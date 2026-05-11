"""
Alert Persistence Service (APS) - Asyncio Version
Persists anomaly detections and alerts to database asynchronously
"""

import time
import signal
import sys
import asyncio
import platform
from sqlalchemy import text
import uuid
import json
from typing import Dict, Any, Optional, List
from datetime import datetime

from config.config import get_config_instance
from src.utilities.logging_setup import get_logger, log_performance
from src.utilities.kafka_utils import AsyncKafkaConsumerManager
from src.utilities.db_utils import get_async_db_session, execute_async_query
from src.utilities.metrics import increment_counter, set_gauge

logger = get_logger(__name__)


class AlertEnricher:
    """Enrich alerts with additional context and metadata"""
    def __init__(self):
        self.threat_intelligence = self._load_threat_intelligence()
        logger.info("Alert enricher initialized")

    def _load_threat_intelligence(self) -> Dict[str, Any]:
        return {
            'known_malicious_ips': set(),
            'known_malicious_domains': set(),
            'attack_patterns': {}
        }

    def enrich_alert(self, anomaly_data: Dict[str, Any]) -> Dict[str, Any]:
        try:
            alert = {
                'alert_id': f"alert_{uuid.uuid4().hex[:16]}",
                'timestamp': datetime.utcnow(),
                'severity': anomaly_data.get('severity', 'MEDIUM'),
                'title': self._generate_title(anomaly_data),
                'description': self._generate_description(anomaly_data),
                'source_ip': anomaly_data.get('source_ip'),
                'destination_ip': anomaly_data.get('destination_ip'),
                'source_port': anomaly_data.get('source_port'),
                'destination_port': anomaly_data.get('destination_port'),
                'protocol': anomaly_data.get('protocol'),
                'anomaly_type': anomaly_data.get('anomaly_type'),
                'confidence_score': anomaly_data.get('confidence_score'),
                'dfa_violation': anomaly_data.get('dfa_violation', False),
                'model_name': anomaly_data.get('model_name'),
                'feature_importance': {},
                'status': 'NEW',
                'metadata': {
                    'detection_id': anomaly_data.get('detection_id'),
                    'packet_count': anomaly_data.get('packet_count'),
                },
                'tags': self._generate_tags(anomaly_data)
            }
            return self._add_threat_intelligence(alert)
        except Exception as e:
            logger.error(f"Error enriching alert: {str(e)}", exc_info=True)
            return {'error': str(e)}

    def _generate_title(self, anomaly_data: Dict[str, Any]) -> str:
        severity = anomaly_data.get('severity', 'UNKNOWN')
        anomaly_type = anomaly_data.get('anomaly_type', 'unknown')
        protocol = anomaly_data.get('protocol', 'UNKNOWN')
        source_ip = anomaly_data.get('source_ip', 'unknown')

        if anomaly_data.get('dfa_violation'):
            return f"{severity} DFA Violation: {protocol} protocol from {source_ip}"
        else:
            return f"{severity} ML Anomaly: {anomaly_type} detected from {source_ip}"

    def _generate_description(self, anomaly_data: Dict[str, Any]) -> str:
        return f"Anomaly detected at {anomaly_data.get('timestamp')}. Type: {anomaly_data.get('anomaly_type')}"

    def _generate_tags(self, anomaly_data: Dict[str, Any]) -> List[str]:
        tags = []
        tags.append(f"severity:{anomaly_data.get('severity', 'unknown').lower()}")
        if anomaly_data.get('dfa_violation'): tags.append('dfa_violation')
        return tags

    def _add_threat_intelligence(self, alert: Dict[str, Any]) -> Dict[str, Any]:
        return alert


class AsyncAlertPersistenceService:
    """
    Async Alert Persistence Service
    """

    def __init__(self, config=None):
        """Initialize APS"""
        self.config = config or get_config_instance()
        self.kafka_consumer: Optional[AsyncKafkaConsumerManager] = None
        self.running = False
        self._shutdown_event = asyncio.Event()

        self.enricher = AlertEnricher()

        self.anomalies_processed = 0
        self.alerts_stored = 0
        self.detections_stored = 0
        self.storage_errors = 0
        self.start_time = None

        logger.info("Async Alert Persistence Service initialized")

    async def initialize(self) -> None:
        """Initialize Kafka consumer and verify database asynchronously"""
        try:
            self.kafka_consumer = AsyncKafkaConsumerManager(
                config=self.config,
                topics=['anomaly_detections'],
                message_handler=self._process_anomaly
            )
            await self.kafka_consumer.consumer_init()

            logger.info("Verifying database connection...")
            async with get_async_db_session() as session:
                await session.execute(text("SELECT 1"))
            logger.info("Async Database connection verified")

            loop = asyncio.get_running_loop()
            if platform.system() != "Windows":
                for sig in (signal.SIGINT, signal.SIGTERM):
                    loop.add_signal_handler(sig, lambda s=sig: asyncio.create_task(self._signal_handler(s)))
            else:
                logger.warning("Signal handling disabled on Windows (use Ctrl+C to stop manually)")

            logger.info("APS resources initialized successfully")

        except Exception as e:
            logger.error(f"Failed to initialize APS: {str(e)}", exc_info=True)
            raise

    async def _signal_handler(self, signum):
        logger.info(f"Received signal {signum}, shutting down APS...")
        if not self._shutdown_event.is_set():
            await self.stop()

    @log_performance(threshold_ms=500)
    async def _process_anomaly(self, message) -> None:
        try:
            anomaly_data = message.value
            if not anomaly_data or not isinstance(anomaly_data, dict):
                logger.warning(f"Skipping invalid message: {anomaly_data}")
                return

            self.anomalies_processed += 1
            detection_stored = await self._store_anomaly_detection(anomaly_data)
            if detection_stored:
                self.detections_stored += 1

            severity = anomaly_data.get('severity', 'LOW')
            if severity in ['HIGH', 'CRITICAL']:
                alert = self.enricher.enrich_alert(anomaly_data)
                if 'error' not in alert:
                    alert_stored = await self._store_alert(alert)
                    if alert_stored:
                        self.alerts_stored += 1

            if self.anomalies_processed % 100 == 0:
                self._update_metrics()

        except Exception as e:
            logger.error(f"Error processing anomaly in APS: {str(e)}", exc_info=True)
            self.storage_errors += 1

    @log_performance(threshold_ms=500)
    async def _store_anomaly_detection(self, anomaly_data: Dict[str, Any]) -> bool:
        try:
            # --- FIX: Use CAST(... AS type) instead of ::type ---
            query = """
                    INSERT INTO anomaly_detections (
                        detection_id, timestamp, anomaly_type, severity, confidence_score,
                        source_ip, destination_ip, source_port, destination_port, protocol,
                        dfa_state, dfa_violation, ml_predictions, feature_vector,
                        model_name, metadata
                    ) VALUES (
                                 :detection_id, :timestamp, :anomaly_type, CAST(:severity AS alert_severity), :confidence_score,
                                 CAST(:source_ip AS inet), CAST(:destination_ip AS inet), :source_port, :destination_port, CAST(:protocol AS protocol_type),
                                 :dfa_state, :dfa_violation, CAST(:ml_predictions AS jsonb), CAST(:feature_vector AS jsonb),
                                 :model_name, CAST(:metadata AS jsonb)
                             ) ON CONFLICT (detection_id) DO NOTHING
                    """

            ts_str = anomaly_data.get('timestamp')
            timestamp_obj = datetime.fromisoformat(ts_str) if ts_str else datetime.utcnow()

            params = {
                'detection_id': anomaly_data.get('detection_id'),
                'timestamp': timestamp_obj,
                'anomaly_type': anomaly_data.get('anomaly_type', 'unknown'),
                'severity': anomaly_data.get('severity', 'MEDIUM'),
                'confidence_score': anomaly_data.get('confidence_score', 0.0),
                'source_ip': anomaly_data.get('source_ip'),
                'destination_ip': anomaly_data.get('destination_ip'),
                'source_port': anomaly_data.get('source_port'),
                'destination_port': anomaly_data.get('destination_port'),
                'protocol': anomaly_data.get('protocol', 'OTHER'),
                'dfa_state': anomaly_data.get('dfa_state'),
                'dfa_violation': anomaly_data.get('dfa_violation', False),
                'ml_predictions': json.dumps(anomaly_data.get('ml_predictions', {})),
                'feature_vector': json.dumps(anomaly_data.get('feature_vector_raw', {})),
                'model_name': ', '.join(anomaly_data.get('models_used', [])),
                'metadata': json.dumps(anomaly_data.get('metadata', {}))
            }

            await execute_async_query(query, params)
            increment_counter('anomaly_detections_stored_total')
            return True

        except Exception as e:
            logger.error(f"Error storing anomaly detection: {str(e)}", exc_info=True)
            return False

    @log_performance(threshold_ms=50)
    async def _store_alert(self, alert: Dict[str, Any]) -> bool:
        try:
            # --- FIX: Use CAST(... AS type) instead of ::type ---
            query = """
                    INSERT INTO alerts (
                        alert_id, timestamp, severity, title, description,
                        source_ip, destination_ip, source_port, destination_port, protocol,
                        anomaly_type, confidence_score, dfa_violation,
                        model_name, feature_importance, status, metadata, tags
                    ) VALUES (
                                 :alert_id, :timestamp, CAST(:severity AS alert_severity), :title, :description,
                                 CAST(:source_ip AS inet), CAST(:destination_ip AS inet), :source_port, :destination_port, CAST(:protocol AS protocol_type),
                                 :anomaly_type, :confidence_score, :dfa_violation,
                                 :model_name, CAST(:feature_importance AS jsonb), CAST(:status AS alert_status),
                                 CAST(:metadata AS jsonb), :tags
                             ) ON CONFLICT (alert_id) DO NOTHING
                    """

            params = {
                'alert_id': alert.get('alert_id'),
                'timestamp': alert.get('timestamp'),
                'severity': alert.get('severity', 'MEDIUM'),
                'title': alert.get('title'),
                'description': alert.get('description'),
                'source_ip': alert.get('source_ip'),
                'destination_ip': alert.get('destination_ip'),
                'source_port': alert.get('source_port'),
                'destination_port': alert.get('destination_port'),
                'protocol': alert.get('protocol', 'OTHER'),
                'anomaly_type': alert.get('anomaly_type'),
                'confidence_score': alert.get('confidence_score', 0.0),
                'dfa_violation': alert.get('dfa_violation', False),
                'model_name': alert.get('model_name'),
                'feature_importance': json.dumps(alert.get('feature_importance', {})),
                'status': alert.get('status', 'NEW'),
                'metadata': json.dumps(alert.get('metadata', {})),
                'tags': alert.get('tags', [])
            }

            await execute_async_query(query, params)
            labels = {'severity': str(alert.get('severity', 'UNKNOWN')), 'anomaly_type': str(alert.get('anomaly_type', 'UNKNOWN'))}
            increment_counter('alerts_generated_total', labels=labels)
            logger.info(f"Alert stored: {params['alert_id']}")
            return True

        except Exception as e:
            logger.error(f"Error storing alert: {str(e)}", exc_info=True)
            return False

    def _update_metrics(self) -> None:
        try:
            if self.start_time:
                elapsed = time.time() - self.start_time
                processing_rate = self.anomalies_processed / elapsed if elapsed > 0 else 0
                set_gauge('aps_processing_rate', processing_rate)
        except Exception as e:
            logger.error(f"Error updating metrics: {str(e)}")

    async def start(self) -> None:
        if self.running: return
        try:
            logger.info("Starting Async Alert Persistence Service...")
            self.running = True
            self.start_time = time.time()
            self._shutdown_event.clear()
            self.kafka_consumer.start_consuming()
            logger.info("APS running, waiting for shutdown signal...")
            await self._shutdown_event.wait()

        except asyncio.CancelledError:
            logger.info("APS start task cancelled.")
        except Exception as e:
            logger.error(f"Error in APS main loop: {str(e)}", exc_info=True)
            if not self._shutdown_event.is_set(): await self.stop()
            raise
        finally:
            logger.info("APS start loop finished.")

    async def stop(self) -> None:
        if not self.running and not self._shutdown_event.is_set(): return
        if self._shutdown_event.is_set(): return

        logger.info("Stopping Async Alert Persistence Service...")
        self.running = False
        self._shutdown_event.set()

        if self.kafka_consumer:
            await self.kafka_consumer.stop_consuming()
            await self.kafka_consumer.close()

        self._update_metrics()
        logger.info("APS stopped")

async def main():
    """Async main entry point for APS service"""
    from src.utilities.logging_setup import setup_logging
    setup_logging()

    service: Optional[AsyncAlertPersistenceService] = None
    try:
        logger.info("=" * 80)
        logger.info("Async Alert Persistence Service (APS) Starting")
        logger.info("=" * 80)

        config = get_config_instance()
        service = AsyncAlertPersistenceService(config)
        await service.initialize()
        await service.start()

    except asyncio.CancelledError:
        logger.info("Main APS task cancelled.")
    except KeyboardInterrupt:
        logger.info("Received keyboard interrupt (shutdown handled by signal)")
    except Exception as e:
        logger.error(f"APS service failed unexpectedly: {str(e)}", exc_info=True)
        if service and service.running:
            await service.stop()
        sys.exit(1)
    finally:
        if service and (service.running or not service._shutdown_event.is_set()):
            logger.info("Ensuring APS shutdown in finally block...")
            await service.stop()
        logger.info("APS service shutdown complete")

if __name__ == "__main__":
    asyncio.run(main())



