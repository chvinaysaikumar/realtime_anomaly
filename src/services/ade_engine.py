"""
Anomaly Detection Engine (ADE) - Asyncio Version with Sklearn Pipeline
ML-based anomaly detection using pre-trained models and preprocessing pipeline
"""

import json
import time
import signal
import sys
import pickle
import numpy as np
import asyncio
import platform
import pandas as pd
from typing import Dict, Any, Optional, List, Tuple
from datetime import datetime
from pathlib import Path

from config.config import get_config_instance
from src.utilities.logging_setup import get_logger, log_performance
from src.utilities.kafka_utils import AsyncKafkaProducerManager, AsyncKafkaConsumerManager
from src.utilities.metrics import (
    increment_counter,
    observe_histogram,
    set_gauge,
    track_ml_prediction
)
from src.models.model_loader import ModelLoader
from src.features.feature_schema import FeatureSchema
# --- ADD THIS IMPORT ---
from src.utilities.db_utils import execute_async_query
# --- END ADDITION ---


logger = get_logger(__name__)

# --- OPTIONAL IMPORTS START ---
try:
    import tensorflow as tf
    TF_AVAILABLE = True
except ImportError:
    TF_AVAILABLE = False

try:
    import onnxruntime as ort
    ONNX_AVAILABLE = True
except ImportError:
    ONNX_AVAILABLE = False
# --- OPTIONAL IMPORTS END ---


class AsyncAnomalyDetectionEngine:
    """
    Async Anomaly Detection Engine with ML inference and preprocessing pipeline
    """

    def __init__(self, config=None):
        """Initialize ADE"""
        self.config = config or get_config_instance()
        self.kafka_consumer: Optional[AsyncKafkaConsumerManager] = None
        self.kafka_producer: Optional[AsyncKafkaProducerManager] = None
        self.running = False
        self._shutdown_event = asyncio.Event()

        self.model_loader = ModelLoader(self.config.model_path)
        self.feature_schema = FeatureSchema() # Assumes this class provides feature lists

        # Load active models
        active_models_str = getattr(self.config, 'active_models', 'isolation_forest')
        self.active_models = [m.strip() for m in active_models_str.split(',')]
        self.model_loader.load_all(self.active_models)

        # Get the full list of required features from the *first* available model's metadata
        self.pipeline_feature_names: List[str] = []
        if self.active_models:
            first_model_name = self.active_models[0]
            metadata = self.model_loader.get_metadata(first_model_name)
            if 'feature_names' in metadata:
                self.pipeline_feature_names = metadata['feature_names']
                logger.info(f"Loaded {len(self.pipeline_feature_names)} feature names from '{first_model_name}' metadata.")
            else:
                # Fallback to schema if metadata is missing feature names
                logger.warning(f"Could not find 'feature_names' in metadata for {first_model_name}. Falling back to FeatureSchema.")
                self.pipeline_feature_names = self.feature_schema.get_all_features()

        if not self.pipeline_feature_names:
            logger.error("CRITICAL: No feature names loaded. Pipeline will fail.")
            # You might want to raise an exception here

        self.flow_stats: Dict[str, Dict[str, Any]] = {} # Tracks bidirectional flow stats

        # Statistics
        self.packets_processed = 0
        self.anomalies_detected = 0
        self.predictions_made = 0
        self.start_time = None

        logger.info("Async Anomaly Detection Engine initialized with Sklearn integration")

    async def initialize(self) -> None:
        """Initialize Kafka connections asynchronously"""
        try:
            self.kafka_consumer = AsyncKafkaConsumerManager(
                config=self.config,
                topics=['validated_packets'],
                message_handler=self._process_packet
            )
            await self.kafka_consumer.consumer_init()

            self.kafka_producer = AsyncKafkaProducerManager(self.config)
            await self.kafka_producer.producer_init()

            loop = asyncio.get_running_loop()
            if platform.system() != "Windows":
                for sig in (signal.SIGINT, signal.SIGTERM):
                    loop.add_signal_handler(sig, lambda s=sig: asyncio.create_task(self._signal_handler(s)))
            else:
                logger.warning("Signal handling disabled on Windows (use Ctrl+C to stop manually)")

            logger.info("ADE resources initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize ADE: {str(e)}", exc_info=True)
            raise

    async def _signal_handler(self, signum):
        """Handle shutdown signals asynchronously"""
        logger.info(f"Received signal {signum}, shutting down ADE...")
        if not self._shutdown_event.is_set():
            await self.stop()

    @log_performance(threshold_ms=100)
    async def _process_packet(self, message) -> None:
        """
        Process a validated packet, calculate features, transform, and run ML inference asynchronously
        """
        try:
            packet_data = message.value
            if not packet_data or not isinstance(packet_data, dict):
                logger.warning(f"Skipping invalid message...")
                return

            self.packets_processed += 1

            # --- 1. Update flow stats ---
            flow_key, is_source_to_dest = self._generate_flow_key(packet_data)
            if flow_key is None:
                return # Skip if key info is missing

            flow_stats = self._update_flow_stats(flow_key, packet_data, is_source_to_dest)

            # --- 2. Calculate RAW features ---
            raw_features_dict = self._calculate_unsw_features(packet_data, flow_stats, is_source_to_dest)
            if raw_features_dict is None:
                return

            # --- 3. Format for sklearn pipeline ---
            try:
                raw_features_values = [raw_features_dict.get(name, 0) for name in self.pipeline_feature_names]
                features_df = pd.DataFrame([raw_features_values], columns=self.pipeline_feature_names)
            except Exception as fmt_e:
                logger.error(f"Error formatting features for pipeline: {fmt_e}. Required: {self.pipeline_feature_names}, Got: {raw_features_dict.keys()}")
                return

            # --- 4. Transform features and Run Inference (in executor) ---
            loop = asyncio.get_running_loop()
            transformed_features, predictions = await loop.run_in_executor(
                None,
                self._transform_and_predict,
                features_df
            )

            if predictions is None:
                return

            self.predictions_made += len(predictions)

            # --- 5. Aggregate predictions and Check DFA ---
            is_anomaly, confidence, anomaly_type = self._aggregate_predictions(predictions)

            # --- FIX: Cast potential numpy.bool_ to standard bool ---
            has_dfa_violation = bool(packet_data.get('has_violations', False))

            # --- 6. Publish if anomaly detected ---
            if is_anomaly or has_dfa_violation:
                self.anomalies_detected += 1
                await self._publish_anomaly_detection(
                    packet_data,
                    raw_features_dict,
                    transformed_features,
                    predictions, is_anomaly, confidence, anomaly_type, has_dfa_violation
                )

            # --- 7. Update metrics ---
            if self.packets_processed % 100 == 0: self._update_metrics()

        except Exception as e:
            logger.error(f"Error processing packet in ADE: {str(e)}", exc_info=True)

    def _calculate_unsw_features(self, packet_data: Dict[str, Any], flow_stats: Dict[str, Any], is_s2d: bool) -> Optional[Dict[str, Any]]:
        """
        Calculates raw feature values based on UNSW-NB15 definitions.
        This now reads from the complex bidirectional flow_stats.
        """
        try:
            features = {}

            # --- Base Features ---
            features['proto'] = packet_data.get('protocol', 'OTHER').lower()
            features['service'] = self._map_service(packet_data.get('protocol'), flow_stats['key_dst_port'], flow_stats['key_src_port'])
            features['state'] = self._map_state(packet_data.get('dfa_state', 'UNK'), packet_data.get('flags', {}))

            # --- Flow Stats Features ---
            features['dur'] = flow_stats.get('duration', 0.0)
            features['spkts'] = flow_stats.get('spkts', 0)
            features['dpkts'] = flow_stats.get('dpkts', 0)
            features['sbytes'] = flow_stats.get('sbytes', 0)
            features['dbytes'] = flow_stats.get('dbytes', 0)

            features['sload'] = flow_stats.get('sload', 0.0)
            features['dload'] = flow_stats.get('dload', 0.0)

            # --- FIX: Renamed smeansz/dmeansz to smean/dmean ---
            features['smean'] = flow_stats.get('smeansz', 0)
            features['dmean'] = flow_stats.get('dmeansz', 0)

            # --- Packet-Specific Features ---
            if is_s2d:
                features['sttl'] = packet_data.get('ttl', 0)
                features['dttl'] = flow_stats.get('last_dttl', 0)
            else:
                features['sttl'] = flow_stats.get('last_sttl', 0)
                features['dttl'] = packet_data.get('ttl', 0)

            # --- Statistical Features ---
            features['rate'] = (flow_stats['spkts'] + flow_stats['dpkts']) / features['dur'] if features['dur'] > 0 else 0
            features['Sjit'] = flow_stats.get('Sjit', 0.0)
            features['Djit'] = flow_stats.get('Djit', 0.0)

            # --- TCP Handshake Features ---
            features['synack'] = flow_stats.get('synack', 0.0)
            features['ackdat'] = flow_stats.get('ackdat', 0.0)
            features['tcprtt'] = (features['synack'] + features['ackdat']) if (features['synack'] > 0 and features['ackdat'] > 0) else 0.0

            # --- FIX: Add placeholders for the last missing columns ---
            features['stcpb'] = 0
            features['dtcpb'] = 0

            # --- Fill ALL other required features that are NOT calculated ---
            for f_name in self.pipeline_feature_names:
                if f_name not in features:
                    features[f_name] = 0

            return features
        except Exception as e:
            logger.error(f"Error calculating UNSW features: {e}", exc_info=True)
            return None

    def _map_service(self, proto: Optional[str], dport: Optional[int], sport: Optional[int]) -> str:
        """Placeholder: Maps protocol/port to UNSW service names."""
        proto = (proto or 'other').lower()
        dport = dport or 0
        sport = sport or 0
        if (dport == 80 or sport == 80) and proto == 'tcp': return 'http'
        if (dport == 21 or sport == 21) and proto == 'tcp': return 'ftp'
        if (dport == 20 or sport == 20) and proto == 'tcp': return 'ftp-data'
        if (dport == 53 or sport == 53) and proto == 'udp': return 'dns'
        if (dport == 22 or sport == 22) and proto == 'tcp': return 'ssh'
        if (dport == 25 or sport == 25) and proto == 'tcp': return 'smtp'
        return '-'

    def _map_state(self, dfa_state: Optional[str], flags: Dict[str, bool]) -> str:
        """Placeholder: Maps PME DFA state to UNSW state values."""
        dfa_state = dfa_state or 'UNK'
        if dfa_state == 'ESTABLISHED': return 'CON'
        if dfa_state in ['FIN_WAIT_1', 'FIN_WAIT_2', 'CLOSE_WAIT', 'CLOSING', 'LAST_ACK', 'TIME_WAIT']: return 'FIN'
        if flags.get('RST'): return 'RST'
        if dfa_state == 'SYN_SENT': return 'SYN'
        return 'UNK' # Default

    def _transform_and_predict(self, features_df: pd.DataFrame) -> Tuple[Optional[np.ndarray], Optional[Dict[str, Dict[str, Any]]]]:
        """
        Applies preprocessing pipeline and runs model inference.
        Designed to be run in an executor thread.
        """
        all_predictions = {}
        transformed_features_output = None
        pipeline_applied = False

        available_models = self.model_loader.get_available_models()
        if not available_models:
            return None, None

        for model_name in available_models:
            artifacts = self.model_loader.get_all_artifacts().get(model_name)
            if not artifacts: continue

            model = artifacts.get('model')
            pipeline = artifacts.get('pipeline')

            if model is None:
                continue

            try:
                current_features_for_model = None

                if pipeline is not None:
                    if not pipeline_applied:
                        start_tfm = time.time()

                        features_df_ordered = features_df[self.pipeline_feature_names]
                        transformed_features_output = pipeline.transform(features_df_ordered)

                        tfm_time = (time.time() - start_tfm) * 1000
                        logger.debug(f"Applied pipeline transformation in {tfm_time:.2f} ms.")
                        pipeline_applied = True

                    if transformed_features_output is None:
                        continue
                    current_features_for_model = transformed_features_output
                else:
                    logger.warning(f"Skipping ML inference for {model_name}: Preprocessing pipeline is missing.")
                    continue

                # --- Run Inference ---
                start_inf = time.time()
                model_pred_result = self._run_single_inference(model_name, model, current_features_for_model)
                inference_time = (time.time() - start_inf) * 1000

                if model_pred_result:
                    model_pred_result['inference_time_ms'] = inference_time
                    all_predictions[model_name] = model_pred_result
                    track_ml_prediction(model_name, model_pred_result['prediction'], inference_time)

            except Exception as e:
                logger.error(f"Error during transform/predict for {model_name}: {e}", exc_info=True)
                all_predictions[model_name] = {'prediction': 'error', 'is_anomaly': False, 'error': str(e)}

        return transformed_features_output, all_predictions

    def _run_single_inference(self, model_name: str, model: Any, features: np.ndarray) -> Optional[Dict[str, Any]]:
        """Runs inference for a single model."""
        try:
            if features.ndim == 1:
                features = features.reshape(1, -1)
            elif features.shape[0] != 1:
                features = features[0].reshape(1, -1)

            # --- Model-specific prediction logic ---
            if 'isolation_forest' in model_name or 'iforest' in model_name:
                prediction = model.predict(features)[0]
                anomaly_score = model.score_samples(features)[0]
                return {
                    'prediction': 'anomaly' if prediction == -1 else 'normal',
                    # --- FIX: Cast numpy.bool_ to standard bool ---
                    'is_anomaly': bool(prediction == -1),
                    'anomaly_score': float(anomaly_score),
                    'confidence': abs(float(anomaly_score))
                }
            elif 'lstm' in model_name and 'tensorflow' in sys.modules:
                features_3d = features.reshape(features.shape[0], 1, features.shape[1])
                prediction = model.predict(features_3d, verbose=0)[0]
                return {
                    'prediction': 'anomaly' if prediction[0] > 0.5 else 'normal',
                    # --- FIX: Cast numpy.bool_ to standard bool ---
                    'is_anomaly': bool(prediction[0] > 0.5),
                    'anomaly_score': float(prediction[0]),
                    'confidence': float(prediction[0])
                }
            elif 'autoencoder' in model_name and 'onnxruntime' in sys.modules:
                features_onnx = features.astype(np.float32)
                input_name = model.get_inputs()[0].name
                output = model.run(None, {input_name: features_onnx})[0]
                reconstruction_error = np.mean((features_onnx - output) ** 2)
                threshold = self.model_loader.get_metadata(model_name).get('threshold', 0.1)
                return {
                    'prediction': 'anomaly' if reconstruction_error > threshold else 'normal',
                    # --- FIX: Cast numpy.bool_ to standard bool ---
                    'is_anomaly': bool(reconstruction_error > threshold),
                    'anomaly_score': float(reconstruction_error),
                    'confidence': min(float(reconstruction_error) / (threshold * 5 + 1e-6), 1.0)
                }
            else:
                return None
        except ValueError as e:
            logger.warning(f"Inference failed for {model_name} (likely missing pipeline): {e}")
            return None
        except Exception as e:
            logger.error(f"Error running single inference for {model_name}: {e}", exc_info=True)
            return None

    def _generate_flow_key(self, packet_data: Dict[str, Any]) -> Tuple[Optional[str], bool]:
        """
        Generates a canonical, bidirectional flow key.
        Returns (flow_key, is_source_to_dest)
        """
        try:
            src_ip = packet_data['source_ip']
            dst_ip = packet_data['destination_ip']
            # --- FIX: Use .get() for ports to handle non-TCP/UDP packets ---
            src_port = packet_data.get('source_port', 0)
            dst_port = packet_data.get('destination_port', 0)
            proto = packet_data.get('protocol', 'UNKNOWN')

            if src_ip < dst_ip or (src_ip == dst_ip and src_port < dst_port):
                key = f"{src_ip}:{src_port}-{dst_ip}:{dst_port}-{proto}"
                is_s2d = True
            else:
                key = f"{dst_ip}:{dst_port}-{src_ip}:{src_port}-{proto}"
                is_s2d = False

            return key, is_s2d
        except KeyError as e:
            logger.warning(f"Packet missing required key for flow generation: {e}")
            return None, False

    def _update_flow_stats(self, flow_key: str, packet_data: Dict[str, Any], is_s2d: bool) -> Dict[str, Any]:
        """
        Updates the bidirectional flow stats for the given packet.
        This is where sbytes, dbytes, spkts, dpkts, etc. are calculated.
        """
        current_time = packet_data.get('capture_timestamp', time.time())
        packet_len = packet_data.get('packet_length', 0)
        flags = packet_data.get('flags', {})

        if flow_key not in self.flow_stats:
            # Initialize stats for a new flow
            self.flow_stats[flow_key] = {
                'start_time': current_time,
                'last_packet_time': current_time,
                'spkts': 0, 'dpkts': 0,
                'sbytes': 0, 'dbytes': 0,
                'key_src_ip': packet_data.get('source_ip', 'N/A') if is_s2d else packet_data.get('destination_ip', 'N/A'),
                'key_dst_ip': packet_data.get('destination_ip', 'N/A') if is_s2d else packet_data.get('source_ip', 'N/A'),
                'key_src_port': packet_data.get('source_port', 0) if is_s2d else packet_data.get('destination_port', 0),
                'key_dst_port': packet_data.get('destination_port', 0) if is_s2d else packet_data.get('source_port', 0),
                's_packet_times': [], 'd_packet_times': [],
                's_jitter_sum': 0.0, 'd_jitter_sum': 0.0,
                'last_sttl': 0, 'last_dttl': 0,
                'tcp_state': 'START',
                'syn_time': 0.0, 'synack_time': 0.0, 'ack_time': 0.0,
                'synack': 0.0, 'ackdat': 0.0
            }

        stats = self.flow_stats[flow_key]
        stats['last_packet_time'] = current_time
        stats['duration'] = max(current_time - stats['start_time'], 1e-6) # Avoid division by zero

        if is_s2d:
            # Packet is Source -> Dest
            stats['spkts'] += 1
            stats['sbytes'] += packet_len
            stats['last_sttl'] = packet_data.get('ttl', 0)
            if stats['s_packet_times']:
                inter_arrival_time = current_time - stats['s_packet_times'][-1]
                stats['s_jitter_sum'] += abs(inter_arrival_time - (stats.get('s_last_iat', inter_arrival_time)))
                stats['s_last_iat'] = inter_arrival_time
            stats['s_packet_times'].append(current_time)
            if len(stats['s_packet_times']) > 20: stats['s_packet_times'].pop(0)

        else:
            # Packet is Dest -> Source
            stats['dpkts'] += 1
            stats['dbytes'] += packet_len
            stats['last_dttl'] = packet_data.get('ttl', 0)
            if stats['d_packet_times']:
                inter_arrival_time = current_time - stats['d_packet_times'][-1]
                stats['d_jitter_sum'] += abs(inter_arrival_time - (stats.get('d_last_iat', inter_arrival_time)))
                stats['d_last_iat'] = inter_arrival_time
            stats['d_packet_times'].append(current_time)
            if len(stats['d_packet_times']) > 20: stats['d_packet_times'].pop(0)

        # --- Update derived stats ---
        stats['sload'] = (stats['sbytes'] * 8) / stats['duration']
        stats['dload'] = (stats['dbytes'] * 8) / stats['duration']
        stats['smeansz'] = stats['sbytes'] / stats['spkts'] if stats['spkts'] > 0 else 0
        stats['dmeansz'] = stats['dbytes'] / stats['dpkts'] if stats['dpkts'] > 0 else 0

        stats['Sjit'] = (stats['s_jitter_sum'] / (stats['spkts'] - 1)) * 1000 if stats['spkts'] > 1 else 0.0 # In ms
        stats['Djit'] = (stats['d_jitter_sum'] / (stats['dpkts'] - 1)) * 1000 if stats['dpkts'] > 1 else 0.0 # In ms

        # --- Simple TCP RTT calculation ---
        if packet_data.get('protocol') == 'TCP':
            if stats['tcp_state'] == 'START' and flags.get('SYN') and not flags.get('ACK') and is_s2d:
                stats['tcp_state'] = 'SYN_SENT'
                stats['syn_time'] = current_time
            elif stats['tcp_state'] == 'SYN_SENT' and flags.get('SYN') and flags.get('ACK') and not is_s2d:
                stats['tcp_state'] = 'SYN_RECV'
                stats['synack_time'] = current_time
                stats['synack'] = current_time - stats['syn_time'] # synack
            elif stats['tcp_state'] == 'SYN_RECV' and flags.get('ACK') and not flags.get('SYN') and is_s2d:
                stats['tcp_state'] = 'ESTABLISHED'
                stats['ack_time'] = current_time
                stats['ackdat'] = current_time - stats['synack_time'] # ackdat

        return stats

    def _cleanup_old_flows(self) -> None:
        current_time = time.time()
        timeout = 300 # 5 minutes
        old_flows = [k for k, stats in self.flow_stats.items() if current_time - stats['last_packet_time'] > timeout]
        for key in old_flows: del self.flow_stats[key]
        logger.debug(f"Cleaned up {len(old_flows)} old flows. Total flows: {len(self.flow_stats)}")

    def _aggregate_predictions(
            self, predictions: Dict[str, Dict[str, Any]]
    ) -> Tuple[bool, float, str]:
        if not predictions: return False, 0.0, 'none'
        valid_preds = [p for p in predictions.values() if 'is_anomaly' in p]
        if not valid_preds: return False, 0.0, 'none'
        anomaly_votes = sum(1 for p in valid_preds if p['is_anomaly'])
        total_valid_votes = len(valid_preds)
        confidences = [p.get('confidence', 0) for p in valid_preds]
        avg_confidence = sum(confidences) / len(confidences) if confidences else 0
        is_anomaly = anomaly_votes > 0 # Any model triggers an anomaly
        anomaly_type = 'ml_detected' if is_anomaly else 'none'
        return is_anomaly, avg_confidence, anomaly_type

    def _calculate_severity(self, confidence: float, has_dfa: bool, has_ml: bool) -> str:
        """Calculates the final severity of an anomaly."""
        if has_dfa:
            return "CRITICAL" # DFA violations are always critical
        if has_ml:
            if confidence > 0.9: return "HIGH"
            if confidence > 0.7: return "MEDIUM"
            return "LOW"
        return "INFO" # Should not happen if called correctly

    async def _publish_anomaly_detection(
            self,
            packet_data: Dict[str, Any],
            raw_features: Dict[str, Any],
            transformed_features: Optional[np.ndarray],
            predictions: Dict[str, Dict[str, Any]],
            is_anomaly: bool,
            confidence: float,
            anomaly_type: str,
            has_dfa_violation: bool
    ) -> None:
        """Publish anomaly detection to Kafka asynchronously"""
        try:
            severity = self._calculate_severity(confidence, has_dfa_violation, is_anomaly)
            flow_key, _ = self._generate_flow_key(packet_data)

            anomaly_detection = {
                'detection_id': f"anomaly_{int(time.time() * 1000)}_{self.anomalies_detected}",
                'timestamp': datetime.utcnow().isoformat(),
                'anomaly_type': anomaly_type if is_anomaly else 'dfa_violation_only',
                'severity': severity,
                'confidence_score': round(confidence, 4) if is_anomaly else 0.0,
                'source_ip': packet_data.get('source_ip'),
                'destination_ip': packet_data.get('destination_ip'),
                'source_port': packet_data.get('source_port', 0),
                'destination_port': packet_data.get('destination_port', 0),
                'protocol': packet_data.get('protocol'),
                'dfa_state': packet_data.get('dfa_state'),
                'dfa_violation': has_dfa_violation,
                'protocol_violations': packet_data.get('protocol_violations', []),
                'ml_predictions': predictions if is_anomaly else {},
                'feature_vector_raw': raw_features,
                # --- FIX: Convert sparse matrix to dense array first ---
                'feature_vector_transformed': transformed_features.toarray().tolist() if transformed_features is not None else [],
                'feature_names_raw': self.pipeline_feature_names, # Use the consistent list
                'models_used': list(predictions.keys()),
                'detection_method': 'hybrid' if has_dfa_violation and is_anomaly else ('dfa' if has_dfa_violation else 'ml'),
                'packet_count': packet_data.get('dfa_packet_count', 0),
                'metadata': {
                    'packet_length': packet_data.get('packet_length'),
                    'payload_size': packet_data.get('payload_size'),
                    'ttl': packet_data.get('ttl')
                }
            }

            await self.kafka_producer.send_message(
                topic='anomaly_detections',
                message=anomaly_detection,
                key=flow_key
            )

            increment_counter(
                "ade_anomalies_detected_total",
                labels={
                    "severity": severity,
                    "detection_method": anomaly_detection["detection_method"]
                }
            )

            logger.info(
                f"Published anomaly {anomaly_detection['detection_id']} "
                f"for flow {flow_key} "
                f"with severity {severity} and confidence {confidence:.4f}"
            )

        except Exception as e:
            logger.error(f"Error publishing anomaly: {e}", exc_info=True)

    # --- ADDED FUNCTION TO SAVE METRICS ---
    async def _save_metrics_to_db(self):
        """
        Periodically calculates and saves system metrics to the database.
        """
        try:
            # Calculate metrics
            processed = self.packets_processed

            # You would need a real way to get CPU/Memory
            # For now, we will use placeholders.
            cpu_usage_placeholder = 0.0
            memory_usage_placeholder = 0.0

            query = """
                    INSERT INTO system_metrics
                    (service_name, cpu_usage, memory_usage_mb, packets_processed, avg_processing_time_ms)
                    VALUES
                        ('ade_engine', :cpu, :mem, :packets, :latency)
                    ON CONFLICT (service_name) DO UPDATE SET
                                                             cpu_usage = EXCLUDED.cpu_usage,
                                                             memory_usage_mb = EXCLUDED.memory_usage_mb,
                                                             packets_processed = EXCLUDED.packets_processed,
                                                             avg_processing_time_ms = EXCLUDED.avg_processing_time_ms,
                                                             timestamp = CURRENT_TIMESTAMP; \
                    """

            params = {
                "cpu": cpu_usage_placeholder,
                "mem": memory_usage_placeholder,
                "packets": self.packets_processed,
                "latency": 0.0 # You'd also need to track this
            }

            # Use is_update_or_delete=True to commit the transaction
            await execute_async_query(query, params, fetch_all=False, is_update_or_delete=True)

            logger.info("Successfully saved ADE metrics to 'system_metrics' table.")

        except Exception as e:
            logger.error(f"Error saving metrics to DB: {e}", exc_info=True)
    # --- END ADDITION ---

    def _update_metrics(self) -> None:
        """Update ADE metrics periodically"""
        try:
            set_gauge("ade_packets_processed_total", self.packets_processed)
            set_gauge("ade_anomalies_detected_total_gauge", self.anomalies_detected)
            set_gauge("ade_predictions_made_total", self.predictions_made)
            logger.debug(
                f"Metrics updated - Packets: {self.packets_processed}, "
                f"Predictions: {self.predictions_made}, Anomalies: {self.anomalies_detected}"
            )
        except Exception as e:
            logger.error(f"Error updating metrics: {e}", exc_info=True)

    async def start(self) -> None:
        if self.running:
            return
        try:
            logger.info("Starting Async ADE...")
            self.running = True
            self.start_time = time.time()
            self._shutdown_event.clear()

            self.kafka_consumer.start_consuming()

            while self.running and not self._shutdown_event.is_set():
                await asyncio.sleep(60) # This loop runs every 60 seconds
                if self.running:
                    self._cleanup_old_flows()
                    self._update_metrics()
                    # --- ADDED THIS LINE to save metrics to DB ---
                    await self._save_metrics_to_db()
                    # --- END ADDITION ---

            logger.info("ADE main loop finished.")
        except asyncio.CancelledError:
            logger.info("ADE start cancelled.")
        except Exception as e:
            logger.error(f"Error in ADE main loop: {e}", exc_info=True)
            await self.stop()
            raise

    async def stop(self) -> None:
        if not self.running and not self._shutdown_event.is_set():
            return
        if self._shutdown_event.is_set():
            return

        logger.info("Stopping Async ADE...")
        self.running = False
        self._shutdown_event.set()

        if self.kafka_consumer:
            await self.kafka_consumer.stop_consuming()
            await self.kafka_consumer.close()

        if self.kafka_producer:
            await self.kafka_producer.flush()
            await self.kafka_producer.close()

        self._update_metrics()
        logger.info("ADE stopped.")

async def main():
    from src.utilities.logging_setup import setup_logging
    setup_logging()

    engine = None
    try:
        logger.info("=" * 80)
        logger.info("Async ADE Starting")
        logger.info("=" * 80)
        config = get_config_instance()
        engine = AsyncAnomalyDetectionEngine(config)
        await engine.initialize()
        await engine.start()
    except asyncio.CancelledError:
        logger.info("Main ADE cancelled.")
    except KeyboardInterrupt:
        logger.info("Keyboard interrupt.")
    except Exception as e:
        logger.error(f"Unhandled exception in ADE main: {e}", exc_info=True)
        sys.exit(1)
    finally:
        if engine and engine.running and not engine._shutdown_event.is_set():
            await engine.stop()
        logger.info("ADE shutdown complete.")


if __name__ == "__main__":
    if platform.system() == "Windows":
        try:
            asyncio.run(main())
        except KeyboardInterrupt:
            logger.info("Ctrl+C detected, stopping...")
    else:
        asyncio.run(main())