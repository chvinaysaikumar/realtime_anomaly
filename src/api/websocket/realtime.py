"""
WebSocket Handling for Real-Time Alerts
"""

import asyncio
import json
from typing import List, Set
from typing import Optional
from fastapi import WebSocket, WebSocketDisconnect

from src.utilities.logging_setup import get_logger
from src.utilities.kafka_utils import AsyncKafkaConsumerManager # Use the async consumer
from config.config import get_config_instance

logger = get_logger(__name__)
config = get_config_instance() # Load config once


class ConnectionManager:
    """Manages active WebSocket connections."""
    def __init__(self):
        self.active_connections: Set[WebSocket] = set()

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.add(websocket)
        logger.info(f"WebSocket connected: {websocket.client.host}:{websocket.client.port}")

    def disconnect(self, websocket: WebSocket):
        self.active_connections.remove(websocket)
        logger.info(f"WebSocket disconnected: {websocket.client.host}:{websocket.client.port}")

    async def broadcast(self, message: str):
        # Use asyncio.gather for concurrent sending
        results = await asyncio.gather(
            *[connection.send_text(message) for connection in self.active_connections],
            return_exceptions=True # Don't crash if one client fails
        )
        # Log any errors during broadcast
        for result in results:
            if isinstance(result, Exception):
                logger.error(f"Error broadcasting to WebSocket client: {result}")

# Create a single instance of the ConnectionManager
manager = ConnectionManager()

# --- Kafka Consumer Task ---

_kafka_consumer_task = None
_kafka_consumer_manager: Optional[AsyncKafkaConsumerManager] = None

async def process_alert_message(message):
    """Callback function to handle incoming Kafka alert messages."""
    try:
        alert_data = message.value # Assumes consumer deserializes JSON
        if alert_data and isinstance(alert_data, dict):
            logger.debug(f"Broadcasting alert: {alert_data.get('alert_id')}")
            # Send the alert data as a JSON string
            await manager.broadcast(json.dumps(alert_data))
        else:
            logger.warning(f"Received invalid alert message format: {alert_data}")
    except Exception as e:
        logger.error(f"Error processing alert message for broadcast: {e}", exc_info=True)

async def start_alert_consumer():
    """Initializes and starts the Kafka consumer for alerts."""
    global _kafka_consumer_manager
    if _kafka_consumer_manager is not None:
        logger.warning("Alert consumer already initialized.")
        return

    logger.info("Initializing Kafka consumer for WebSocket alerts...")
    try:
        # Use a specific consumer group for websockets, read latest messages
        _kafka_consumer_manager = AsyncKafkaConsumerManager(
            config=config,
            topics=['alerts'], # Consume from the 'alerts' topic
            group_id='dashboard_websocket_group', # Unique group ID
            message_handler=process_alert_message
        )
        # Set auto_offset_reset to 'latest' if not already configured in main config
        _kafka_consumer_manager.consumer_config_overrides = {'auto_offset_reset': 'latest'}

        # --- FIX APPLIED HERE ---
        await _kafka_consumer_manager.consumer_init()
        # --- END FIX ---

        _kafka_consumer_manager.start_consuming() # Starts the background consumption task
        logger.info("✅ Kafka consumer for WebSocket alerts started.")
    except Exception as e:
        logger.error(f"❌ Failed to start Kafka consumer for WebSocket alerts: {e}", exc_info=True)
        _kafka_consumer_manager = None # Ensure it's None on failure

async def stop_alert_consumer():
    """Stops the Kafka consumer for alerts."""
    global _kafka_consumer_manager
    if _kafka_consumer_manager:
        logger.info("Stopping Kafka consumer for WebSocket alerts...")
        await _kafka_consumer_manager.stop_consuming()
        await _kafka_consumer_manager.close()
        _kafka_consumer_manager = None
        logger.info("✅ Kafka consumer for WebSocket alerts stopped.")

# --- WebSocket Endpoint ---

async def websocket_alerts_endpoint(websocket: WebSocket):
    """The FastAPI endpoint function for handling WebSocket connections."""
    await manager.connect(websocket)
    try:
        # Keep the connection open. Handle potential messages from client if needed.
        while True:
            # You might receive keep-alive pings or other messages
            data = await websocket.receive_text()
            logger.debug(f"Received message from WebSocket client: {data}")
            # Example: Handle a simple ping
            if data.lower() == "ping":
                await websocket.send_text("pong")

    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception as e:
        logger.error(f"WebSocket error: {e}", exc_info=True)
        manager.disconnect(websocket)
        # Ensure connection is closed if error occurs
        try:
            await websocket.close(code=1011) # Internal error
        except RuntimeError: # Handle cases where connection might already be closed
            pass




