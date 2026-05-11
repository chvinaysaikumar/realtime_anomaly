"""
Packet Capture Agent (PCA) - Asyncio Version
Captures network packets and publishes them to Kafka for processing asynchronously
"""

import time
import json
import signal
import sys
import asyncio
import base64
import platform
from datetime import datetime
from typing import Optional, Dict, Any

# --- FIX: Import scapy properly to avoid pickling issues on Windows ---
from scapy.all import sniff, IP, TCP, UDP, ICMP, DNS, Raw
from scapy.layers.http import HTTPRequest

from config.config import get_config_instance
from src.utilities.logging_setup import get_logger, log_performance
from src.utilities.kafka_utils import AsyncKafkaProducerManager
from src.utilities.metrics import (
    increment_counter,
    observe_histogram,
    set_gauge
)

logger = get_logger(__name__)


class PacketCaptureAgent:
    """
    High-performance async packet capture agent with Kafka integration
    """

    def __init__(self, config=None):
        self.config = config or get_config_instance()
        self.kafka_producer: Optional[AsyncKafkaProducerManager] = None
        self.running = False
        self.packets_captured = 0
        self.packets_published = 0
        self.packets_dropped = 0
        self.start_time = None
        self._shutdown_event = asyncio.Event()

        self.packet_queue = asyncio.Queue(maxsize=self.config.max_packet_queue_size)

        self.interface = self.config.capture.interface
        self.filter = self.config.capture.filter
        self.snaplen = self.config.capture.snaplen
        self.promisc = self.config.capture.promisc

        logger.info(
            "Async Packet Capture Agent initialized",
            extra={
                'interface': self.interface,
                'filter': self.filter,
                'snaplen': self.snaplen,
                'promisc': self.promisc,
                'queue_size': self.config.max_packet_queue_size
            }
        )

    async def initialize(self) -> None:
        """Initialize Kafka producer and other async resources"""
        try:
            self.kafka_producer = AsyncKafkaProducerManager(self.config)
            # --- CRITICAL FIX: Call the new init method ---
            await self.kafka_producer.producer_init()
            # ----------------------------------------------

            loop = asyncio.get_running_loop()
            # Windows doesn't support add_signal_handler for SIGINT/SIGTERM in the same way
            if platform.system() != "Windows":
                for sig in (signal.SIGINT, signal.SIGTERM):
                    loop.add_signal_handler(sig, lambda s=sig: asyncio.create_task(self._signal_handler(s)))
            else:
                logger.warning("Signal handling disabled on Windows (use Ctrl+C to stop manually)")

            logger.info("Async Packet Capture Agent resources initialized")

        except Exception as e:
            logger.error(f"Failed to initialize PCA: {str(e)}", exc_info=True)
            raise

    async def _signal_handler(self, signum):
        """Handle shutdown signals asynchronously"""
        logger.info(f"Received signal {signum}, initiating graceful shutdown...")
        if not self._shutdown_event.is_set():
            await self.stop()

    @log_performance(threshold_ms=500)
    def _extract_packet_data(self, packet) -> Optional[Dict[str, Any]]:
        """
        Extract relevant information from packet
        """
        try:
            packet_data = {
                'timestamp': datetime.utcnow().isoformat(),
                'capture_timestamp': time.time(),
                'packet_length': len(packet)
            }
            if IP in packet:
                ip_layer = packet[IP]
                packet_data.update({
                    'source_ip': ip_layer.src,
                    'destination_ip': ip_layer.dst,
                    'protocol_number': ip_layer.proto,
                    'ttl': ip_layer.ttl
                })
                if TCP in packet:
                    tcp_layer = packet[TCP]
                    packet_data.update({
                        'protocol': 'TCP',
                        'source_port': tcp_layer.sport,
                        'destination_port': tcp_layer.dport,
                        'flags': {
                            'SYN': bool(tcp_layer.flags & 0x02),
                            'ACK': bool(tcp_layer.flags & 0x10),
                            'FIN': bool(tcp_layer.flags & 0x01),
                            'RST': bool(tcp_layer.flags & 0x04),
                            'PSH': bool(tcp_layer.flags & 0x08),
                            'URG': bool(tcp_layer.flags & 0x20)
                        },
                        'payload_size': len(tcp_layer.payload) if tcp_layer.payload else 0
                    })
                elif UDP in packet:
                    udp_layer = packet[UDP]
                    packet_data.update({
                        'protocol': 'UDP',
                        'source_port': udp_layer.sport,
                        'destination_port': udp_layer.dport,
                        'payload_size': len(udp_layer.payload) if udp_layer.payload else 0
                    })
                elif ICMP in packet:
                    icmp_layer = packet[ICMP]
                    packet_data.update({
                        'protocol': 'ICMP',
                        'icmp_type': icmp_layer.type,
                        'icmp_code': icmp_layer.code,
                        'payload_size': len(icmp_layer.payload) if icmp_layer.payload else 0
                    })
                else:
                    packet_data['protocol'] = 'OTHER'
            else:
                return None

            if Raw in packet:
                packet_data['raw_payload'] = base64.b64encode(bytes(packet[Raw])).decode('utf-8')

            return packet_data
        except Exception as e:
            # Only log occasionally to avoid flooding
            if self.packets_dropped % 100 == 0:
                logger.error(f"Error extracting packet data: {str(e)}")
            increment_counter('packet_extraction_errors_total')
            return None

    async def _publish_packet(self, packet_data: Dict[str, Any]) -> bool:
        """
        Publish packet data to Kafka asynchronously
        """
        try:
            key = f"{packet_data.get('source_ip')}:{packet_data.get('destination_ip')}:{packet_data.get('protocol')}"

            success = await self.kafka_producer.send_message(
                topic='raw_packets',
                message=packet_data,
                key=key
            )

            if success:
                self.packets_published += 1
                increment_counter('packets_captured_total', {'protocol': packet_data.get('protocol', 'UNKNOWN')})
                if 'capture_timestamp' in packet_data:
                    processing_time_ms = (time.time() - packet_data['capture_timestamp']) * 1000
                    observe_histogram('packet_processing_duration_seconds', processing_time_ms / 1000, {'protocol': packet_data.get('protocol', 'UNKNOWN')})
            else:
                self.packets_dropped += 1
                increment_counter('packets_dropped_total')

            return success

        except Exception as e:
            logger.error(f"Error publishing packet: {str(e)}", exc_info=True)
            self.packets_dropped += 1
            increment_counter('packets_dropped_total')
            return False

    def _packet_callback(self, packet) -> None:
        """
        Callback function for each captured packet (runs in sniffer thread)
        """
        self.packets_captured += 1
        # Optimization: Don't extract if queue is full to save CPU
        if self.packet_queue.full():
            self.packets_dropped += 1
            increment_counter('packets_dropped_total')
            return

        packet_data = self._extract_packet_data(packet)

        if packet_data:
            try:
                self.packet_queue.put_nowait(packet_data)
            except asyncio.QueueFull:
                # Should be rare due to check above, but possible race condition
                self.packets_dropped += 1
                increment_counter('packets_dropped_total')

        if self.packets_captured % 1000 == 0:
            self._update_metrics()

    def _update_metrics(self) -> None:
        """Update system metrics"""
        try:
            if self.start_time:
                elapsed_time = time.time() - self.start_time
                capture_rate = self.packets_captured / elapsed_time if elapsed_time > 0 else 0
                set_gauge('packet_capture_rate', capture_rate)
                set_gauge('packet_queue_size', self.packet_queue.qsize())
        except Exception:
            pass # Ignore metric errors during high load

    async def _kafka_publisher_task(self):
        """Async task to read from queue and publish to Kafka"""
        logger.info("Kafka publisher task started.")
        while self.running:
            try:
                packet_data = await asyncio.wait_for(self.packet_queue.get(), timeout=1.0)
                await self._publish_packet(packet_data)
                self.packet_queue.task_done()
            except asyncio.TimeoutError:
                continue
            except Exception as e:
                logger.error(f"Error in Kafka publisher task: {e}", exc_info=True)
                await asyncio.sleep(0.1)
        logger.info("Kafka publisher task finished.")

    def _run_sniffer(self):
        """Helper method to run sniff in executor without lambda"""
        sniff(
            iface=self.interface if self.interface != 'any' else None,
            filter=self.filter if self.filter else None,
            prn=self._packet_callback,
            store=False,
            # Use a simple check for stop_filter
            stop_filter=lambda x: self._shutdown_event.is_set()
        )

    async def start(self) -> None:
        """Start packet capture"""
        if self.running: return
        logger.info("Starting async packet capture...")
        self.running = True
        self.start_time = time.time()
        self._shutdown_event.clear()

        loop = asyncio.get_running_loop()
        publisher_task = asyncio.create_task(self._kafka_publisher_task())

        # Use a dedicated method instead of lambda for better pickling support if needed
        sniffer_task = loop.run_in_executor(None, self._run_sniffer)

        try:
            done, pending = await asyncio.wait(
                [sniffer_task, publisher_task],
                return_when=asyncio.FIRST_COMPLETED
            )
            # ... (error handling same as before) ...
        except Exception as e:
            logger.error(f"Error during packet capture run: {str(e)}", exc_info=True)
            if not self._shutdown_event.is_set():
                await self.stop()
            raise
        finally:
            # Ensure publisher is cancelled if sniffer dies first
            if not publisher_task.done():
                publisher_task.cancel()
            self.running = False
            logger.info("Async capture loop finished.")

    async def stop(self) -> None:
        """Stop packet capture"""
        if not self.running: return
        logger.info("Stopping async packet capture...")
        self.running = False
        self._shutdown_event.set()
        await asyncio.sleep(1) # Grace period

        if self.kafka_producer:
            await self.kafka_producer.flush()
            await self.kafka_producer.close()

        self._update_metrics()
        elapsed = time.time() - self.start_time if self.start_time else 0
        logger.info("Packet capture stopped", extra={'captured': self.packets_captured, 'dropped': self.packets_dropped, 'time': elapsed})

    def get_stats(self) -> Dict[str, Any]:
        elapsed = time.time() - self.start_time if self.start_time else 0
        return {
            "packets_captured": self.packets_captured,
            "packets_published": self.packets_published,
            "packets_dropped": self.packets_dropped,
            "capture_rate": self.packets_captured / elapsed if elapsed > 0 else 0,
            "uptime_sec": round(elapsed, 2)
        }

async def main():
    from src.utilities.logging_setup import setup_logging
    setup_logging()
    agent = None
    try:
        config = get_config_instance()
        agent = PacketCaptureAgent(config)
        await agent.initialize()
        await agent.start()
    except (KeyboardInterrupt, asyncio.CancelledError):
        pass
    except Exception as e:
        logger.error(f"PCA failed: {e}", exc_info=True)
    finally:
        if agent: await agent.stop()

if __name__ == "__main__":
    asyncio.run(main())



