"""
Protocol Model Engine (PME)
Validates network packets against DFA state machines for protocol behavior
"""

import json
import time
import signal
import sys
import asyncio
import platform
from typing import Dict, Any, Optional, List, Tuple
from datetime import datetime
from collections import defaultdict

from config.config import get_config_instance
from src.utilities.logging_setup import get_logger, log_performance
from src.utilities.kafka_utils import AsyncKafkaProducerManager, AsyncKafkaConsumerManager
from src.state.redis_manager import AsyncRedisManager
from src.utilities.metrics import (
    increment_counter,
    observe_histogram,
    set_gauge
)

logger = get_logger(__name__)

class DFAStateMachine:
    """Deterministic Finite Automaton for protocol validation"""
    def __init__(self, protocol: str, rules: Dict[str, Any]):
        self.protocol = protocol
        self.rules = rules
        self.initial_state = rules.get('initial_state', 'CLOSED')
        self.final_states = set(rules.get('final_states', []))
        self.states = rules.get('states', {})
        self.timeout_seconds = rules.get('timeout_seconds', 300)
        self.global_anomaly_rules = rules.get('global_anomaly_rules', [])
        logger.debug(f"DFA initialized for {protocol} with {len(self.states)} states")

    def get_valid_transitions(self, current_state: str) -> List[Dict[str, Any]]:
        state_config = self.states.get(current_state, {})
        return state_config.get('transitions', [])

    def validate_transition(
            self,
            current_state: str,
            packet_data: Dict[str, Any]
    ) -> Tuple[bool, Optional[str], List[str]]:
        violations = []
        transitions = self.get_valid_transitions(current_state)
        if not transitions:
            if current_state in self.final_states: return True, current_state, []
            else: violations.append(f"No transitions defined from state {current_state}"); return False, None, violations

        for transition in transitions:
            if self._matches_transition(transition, packet_data):
                next_state = transition.get('next_state')
                state_config = self.states.get(current_state, {})
                state_violations = self._check_state_anomalies(state_config.get('anomaly_rules', []), packet_data)
                return True, next_state, state_violations

        violations.append(f"Invalid transition from {current_state} with trigger {packet_data.get('trigger', 'UNKNOWN')}")
        return False, None, violations

    def _matches_transition(self, transition: Dict[str, Any], packet_data: Dict[str, Any]) -> bool:
        trigger = transition.get('trigger')
        packet_trigger = self._extract_trigger(packet_data)
        if trigger and trigger != packet_trigger: return False

        required_flags = transition.get('flags', {})
        if required_flags:
            packet_flags = packet_data.get('flags', {})
            for flag, required_value in required_flags.items():
                if packet_flags.get(flag, False) != required_value: return False
        return True

    def _extract_trigger(self, packet_data: Dict[str, Any]) -> str:
        protocol = packet_data.get('protocol')
        if protocol == 'TCP':
            flags = packet_data.get('flags', {})
            if flags.get('SYN') and not flags.get('ACK'): return 'SYN'
            elif flags.get('SYN') and flags.get('ACK'): return 'SYN_ACK'
            elif flags.get('ACK') and not flags.get('SYN'): return 'ACK'
            elif flags.get('FIN'): return 'FIN'
            elif flags.get('RST'): return 'RST'
            return 'DATA'
        elif protocol == 'UDP': return 'PACKET'
        elif protocol == 'HTTP':
            if 'http' in packet_data:
                method = packet_data['http'].get('method')
                return 'REQUEST' if method else 'RESPONSE'
            return 'DATA'
        elif protocol == 'DNS':
            if 'dns' in packet_data:
                is_query = packet_data['dns'].get('is_query', True)
                return 'QUERY' if is_query else 'RESPONSE'
            return 'PACKET'
        elif protocol == 'ICMP':
            icmp_type = packet_data.get('icmp_type', 0)
            if icmp_type == 8: return 'ECHO_REQUEST'
            elif icmp_type == 0: return 'ECHO_REPLY'
            return 'OTHER'
        return 'UNKNOWN'

    def _check_state_anomalies(self, anomaly_rules: List[Dict[str, Any]], packet_data: Dict[str, Any]) -> List[str]:
        violations = []
        return violations

    def check_global_anomalies(self, packet_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        anomalies = []
        return anomalies

class AsyncProtocolModelEngine:
    """
    Main Protocol Model Engine for DFA-based packet validation
    """

    def __init__(self, config=None):
        """Initialize PME"""
        self.config = config or get_config_instance()
        self.kafka_consumer: Optional[AsyncKafkaConsumerManager] = None
        self.kafka_producer: Optional[AsyncKafkaProducerManager] = None
        self.redis_manager: Optional[AsyncRedisManager] = None
        self.running = False
        self._shutdown_event = asyncio.Event()

        self.dfa_rules = self._load_dfa_rules()
        self.dfa_machines: Dict[str, DFAStateMachine] = {}
        self._initialize_dfa_machines()

        self.packets_processed = 0
        self.packets_validated = 0
        self.packets_violated = 0
        self.start_time = None

        logger.info("Protocol Model Engine initialized")

    def _load_dfa_rules(self) -> Dict[str, Any]:
        try:
            with open(self.config.dfa_rules_file, 'r') as f:
                rules = json.load(f)
            logger.info(f"Loaded DFA rules for {len(rules.get('protocols', {}))} protocols")
            return rules
        except Exception as e:
            logger.error(f"Failed to load DFA rules: {str(e)}", exc_info=True)
            raise

    def _initialize_dfa_machines(self) -> None:
        protocols = self.dfa_rules.get('protocols', {})
        for protocol_name, protocol_rules in protocols.items():
            try:
                dfa = DFAStateMachine(protocol_name, protocol_rules)
                self.dfa_machines[protocol_name] = dfa
                logger.info(f"DFA machine initialized for {protocol_name}")
            except Exception as e:
                logger.error(f"Failed to initialize DFA for {protocol_name}: {str(e)}")

    async def initialize(self) -> None:
        """Initialize Kafka and Redis connections asynchronously"""
        try:
            self.kafka_consumer = AsyncKafkaConsumerManager(
                config=self.config,
                topics=['raw_packets'],
                message_handler=self._process_packet
            )
            await self.kafka_consumer.consumer_init()

            self.kafka_producer = AsyncKafkaProducerManager(self.config)
            await self.kafka_producer.producer_init()

            self.redis_manager = AsyncRedisManager()
            await self.redis_manager.initialize(self.config)

            loop = asyncio.get_running_loop()
            # --- FIX: Windows compatibility check ---
            if platform.system() != "Windows":
                for sig in (signal.SIGINT, signal.SIGTERM):
                    loop.add_signal_handler(sig, lambda s=sig: asyncio.create_task(self._signal_handler(s)))
            else:
                logger.warning("Signal handling disabled on Windows (use Ctrl+C to stop manually)")
            # ----------------------------------------

            logger.info("PME resources initialized successfully")

        except Exception as e:
            logger.error(f"Failed to initialize PME: {str(e)}", exc_info=True)
            raise

    async def _signal_handler(self, signum):
        """Handle shutdown signals asynchronously"""
        logger.info(f"Received signal {signum}, shutting down PME...")
        if not self._shutdown_event.is_set():
            await self.stop()

    @log_performance(threshold_ms=50)
    async def _process_packet(self, message) -> None:
        """
        Process a single packet message from Kafka asynchronously
        """
        try:
            packet_data = message.value
            if not packet_data or not isinstance(packet_data, dict):
                logger.warning(f"Skipping invalid message: {packet_data}")
                return

            protocol = packet_data.get('protocol', 'UNKNOWN')
            self.packets_processed += 1

            flow_key = self._generate_flow_key(packet_data)
            flow_state = await self._get_flow_state(flow_key, protocol)

            dfa = self.dfa_machines.get(protocol)
            if not dfa:
                # logger.debug(f"No DFA machine for protocol: {protocol}")
                await self._publish_validated_packet(packet_data, flow_state, [], [])
                return

            is_valid, next_state, state_violations = dfa.validate_transition(
                flow_state['current_state'], packet_data
            )
            global_anomalies = dfa.check_global_anomalies(packet_data)

            if is_valid and next_state:
                await self._update_flow_state(flow_key, flow_state, next_state, packet_data)
                self.packets_validated += 1
            else:
                self.packets_violated += 1
                increment_counter('pme_packets_violated_total', {'protocol': protocol})

            if next_state and next_state != flow_state['current_state']:
                increment_counter('pme_dfa_transitions_total', {'protocol': protocol, 'from_state': flow_state['current_state'], 'to_state': next_state})

            await self._publish_validated_packet(
                packet_data, flow_state, state_violations, global_anomalies, next_state
            )

            if self.packets_processed % 1000 == 0:
                self._update_metrics()

        except Exception as e:
            logger.error(f"Error processing packet: {str(e)}", exc_info=True)
            increment_counter('packet_processing_errors_total')

    def _generate_flow_key(self, packet_data: Dict[str, Any]) -> str:
        src_ip = packet_data.get('source_ip', 'unknown')
        dst_ip = packet_data.get('destination_ip', 'unknown')
        protocol = packet_data.get('protocol', 'UNKNOWN')
        src_port = packet_data.get('source_port', 0)
        dst_port = packet_data.get('destination_port', 0)
        return f"{src_ip}:{src_port}:{dst_ip}:{dst_port}:{protocol}"

    async def _get_flow_state(self, flow_key: str, protocol: str) -> Dict[str, Any]:
        """Get or create flow state from Redis asynchronously"""
        try:
            state_json = await self.redis_manager.get(
                flow_key,
                prefix=self.config.redis.dfa_state_prefix,
                deserialize=False
            )

            if state_json:
                try:
                    return json.loads(state_json)
                except json.JSONDecodeError:
                    logger.warning(f"Invalid JSON in Redis for key {flow_key}. Creating new state.")

            dfa = self.dfa_machines.get(protocol)
            initial_state = dfa.initial_state if dfa else 'UNKNOWN'
            new_state = {
                'current_state': initial_state,
                'created_at': time.time(),
                'updated_at': time.time(),
                'packet_count': 0,
                'violations': [],
                'state_history': [initial_state]
            }

            await self.redis_manager.set(
                flow_key,
                new_state,
                ttl=self.config.redis.dfa_state_ttl,
                prefix=self.config.redis.dfa_state_prefix
            )
            return new_state

        except Exception as e:
            logger.error(f"Error getting flow state: {str(e)}")
            return {
                'current_state': 'UNKNOWN',
                'created_at': time.time(),
                'updated_at': time.time(),
                'packet_count': 0,
                'violations': [],
                'state_history': []
            }

    async def _update_flow_state(
            self,
            flow_key: str,
            flow_state: Dict[str, Any],
            next_state: str,
            packet_data: Dict[str, Any]
    ) -> None:
        """Update flow state in Redis asynchronously"""
        try:
            flow_state['current_state'] = next_state
            flow_state['updated_at'] = time.time()
            flow_state['packet_count'] = flow_state.get('packet_count', 0) + 1
            flow_state['state_history'].append(next_state)
            if len(flow_state['state_history']) > 100:
                flow_state['state_history'] = flow_state['state_history'][-100:]

            await self.redis_manager.set(
                flow_key,
                flow_state,
                ttl=self.config.redis.dfa_state_ttl,
                prefix=self.config.redis.dfa_state_prefix
            )
        except Exception as e:
            logger.error(f"Error updating flow state: {str(e)}")

    async def _publish_validated_packet(
            self,
            packet_data: Dict[str, Any],
            flow_state: Dict[str, Any],
            state_violations: List[str],
            global_anomalies: List[Dict[str, Any]],
            next_state: Optional[str] = None
    ) -> None:
        """Publish validated packet to Kafka asynchronously"""
        try:
            validated_packet = {
                **packet_data,
                'validation_timestamp': datetime.utcnow().isoformat(),
                'dfa_state': flow_state['current_state'],
                'dfa_next_state': next_state,
                'dfa_packet_count': flow_state.get('packet_count', 0),
                'validation_status': 'VALID' if not state_violations else 'VIOLATED',
                'protocol_violations': state_violations,
                'global_anomalies': global_anomalies,
                'has_violations': len(state_violations) > 0 or len(global_anomalies) > 0
            }

            await self.kafka_producer.send_message(
                topic='validated_packets',
                message=validated_packet,
                key=self._generate_flow_key(packet_data)
            )

            increment_counter('pme_packets_processed_total')

        except Exception as e:
            logger.error(f"Error publishing validated packet: {str(e)}")

    def _update_metrics(self) -> None:
        try:
            elapsed_time = time.time() - self.start_time if self.start_time else 0
            processing_rate = self.packets_processed / elapsed_time if elapsed_time > 0 else 0
            set_gauge('pme_packets_processed_total', self.packets_processed)
            logger.debug(f"PME metrics updated. Rate: {processing_rate:.2f} pps")
        except Exception as e:
            logger.error(f"Error updating metrics: {str(e)}")

    async def start(self) -> None:
        """Start PME service asynchronously"""
        if self.running:
            logger.warning("PME already running.")
            return
        try:
            logger.info("Starting Async Protocol Model Engine...")
            self.running = True
            self.start_time = time.time()
            self._shutdown_event.clear()

            self.kafka_consumer.start_consuming()

            logger.info("PME running, waiting for shutdown signal...")
            await self._shutdown_event.wait()

        except asyncio.CancelledError:
            logger.info("PME start task cancelled.")
        except Exception as e:
            logger.error(f"Error in PME main loop: {str(e)}", exc_info=True)
            if not self._shutdown_event.is_set():
                await self.stop()
            raise
        finally:
            logger.info("PME start loop finished.")

    async def stop(self) -> None:
        """Stop PME service asynchronously"""
        if not self.running and self._shutdown_event.is_set():
            return
        if self._shutdown_event.is_set():
            return

        logger.info("Stopping Async Protocol Model Engine...")
        self.running = False
        self._shutdown_event.set()

        if self.kafka_consumer:
            await self.kafka_consumer.stop_consuming()
            await self.kafka_consumer.close()

        if self.kafka_producer:
            await self.kafka_producer.flush()
            await self.kafka_producer.close()

        if self.redis_manager:
            await self.redis_manager.close()

        self._update_metrics()
        elapsed = time.time() - self.start_time if self.start_time else 0
        logger.info(
            "PME stopped",
            extra={
                'packets_processed': self.packets_processed,
                'packets_validated': self.packets_validated,
                'packets_violated': self.packets_violated,
                'elapsed_time_seconds': round(elapsed, 2)
            }
        )


async def main():
    """Async main entry point for PME service"""
    # --- ADDED: Call setup_logging ---
    from src.utilities.logging_setup import setup_logging
    setup_logging()

    engine: Optional[AsyncProtocolModelEngine] = None
    try:
        logger.info("=" * 80)
        logger.info("Async Protocol Model Engine (PME) Starting")
        logger.info("=" * 80)

        config = get_config_instance()
        engine = AsyncProtocolModelEngine(config)
        await engine.initialize()

        await engine.start()

    except asyncio.CancelledError:
        logger.info("Main task cancelled during startup or run.")
    except KeyboardInterrupt:
        logger.info("Received keyboard interrupt (shutdown handled by signal)")
    except Exception as e:
        logger.error(f"PME service failed unexpectedly: {str(e)}", exc_info=True)
        if engine and engine.running:
            await engine.stop()
        sys.exit(1)
    finally:
        if engine and not engine._shutdown_event.is_set():
            logger.info("Ensuring engine shutdown in finally block...")
            await engine.stop()
        logger.info("PME service shutdown complete")

if __name__ == "__main__":
    asyncio.run(main())
