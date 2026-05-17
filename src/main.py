#!/usr/bin/env python3
"""
growattslawek - Growatt Inverter MQTT Bridge
Captures data from Growatt inverters on port 5279,
forwards to Growatt cloud server, and publishes to MQTT/Home Assistant.
"""

import logging
import signal
import sys
import time
import threading
import os

from config import load_config
from growatt_server import GrowattServer
from growatt_protocol import InverterData
from mqtt_client import MQTTClient
from ha_discovery import HomeAssistantDiscovery


def setup_logging(level: str):
    """Configure logging."""
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    
    # Create logs directory
    os.makedirs('/app/logs', exist_ok=True)
    
    handlers = [
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('/app/logs/growattslawek.log')
    ]

    logging.basicConfig(
        level=numeric_level,
        format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S',
        handlers=handlers
    )

    # Suppress noisy loggers
    logging.getLogger('paho').setLevel(logging.WARNING)


class GrowattBridge:
    """Main application class."""

    def __init__(self):
        self.config = load_config()
        self._running = False
        self._mqtt_client: MQTTClient = None
        self._ha_discovery: HomeAssistantDiscovery = None
        self._growatt_server: GrowattServer = None
        self._stats = {
            'packets_received': 0,
            'mqtt_published': 0,
            'inverters_seen': set(),
            'start_time': time.time()
        }

    def start(self):
        """Start the bridge application."""
        logger.info("=" * 60)
        logger.info("  growattslawek - Growatt MQTT Bridge")
        logger.info("  github.com/YOUR_USERNAME/growattslawek")
        logger.info("=" * 60)
        logger.info(f"Config: MQTT={self.config.mqtt.host}:{self.config.mqtt.port}")
        logger.info(f"Config: Forward={self.config.growatt.forward_host}:{self.config.growatt.forward_port}")
        logger.info(f"Config: HA Discovery={'enabled' if self.config.ha.discovery_enabled else 'disabled'}")

        self._running = True

        # Setup MQTT
        self._mqtt_client = MQTTClient(self.config.mqtt)
        self._mqtt_client.connect()

        # Wait for MQTT connection
        timeout = 30
        start = time.time()
        while not self._mqtt_client.is_connected and time.time() - start < timeout:
            logger.info("Waiting for MQTT connection...")
            time.sleep(2)

        if not self._mqtt_client.is_connected:
            logger.warning("MQTT not connected, will retry in background")

        # Setup HA Discovery
        if self.config.ha.discovery_enabled:
            self._ha_discovery = HomeAssistantDiscovery(
                mqtt_client=self._mqtt_client,
                discovery_prefix=self.config.mqtt.discovery_prefix,
                topic_prefix=self.config.mqtt.topic_prefix
            )

        # Start stats thread
        stats_thread = threading.Thread(
            target=self._stats_loop,
            daemon=True,
            name="stats"
        )
        stats_thread.start()

        # Start Growatt server (blocking)
        self._growatt_server = GrowattServer(
            config=self.config.growatt,
            on_data_callback=self._on_inverter_data
        )

        try:
            self._growatt_server.start()
        except KeyboardInterrupt:
            self.stop()

    def _on_inverter_data(self, data: InverterData):
        """Callback when inverter data is received."""
        try:
            self._stats['packets_received'] += 1
            self._stats['inverters_seen'].add(data.inverter_serial or data.serial_number)

            logger.info(
                f"📊 Inverter {data.inverter_serial}: "
                f"PV={data.ppv:.1f}W | "
                f"AC={data.pac:.1f}W | "
                f"Today={data.energy_today:.2f}kWh | "
                f"Total={data.energy_total:.2f}kWh | "
                f"Temp={data.temperature:.1f}°C"
            )

            # Publish HA Discovery
            if self._ha_discovery and data.inverter_serial:
                self._ha_discovery.publish_discovery(
                    inverter_serial=data.inverter_serial,
                    device_name=f"Growatt {data.inverter_serial}"
                )

            # Publish to MQTT
            if self._mqtt_client:
                self._mqtt_client.publish_inverter_data(
                    inverter_data=data,
                    topic_prefix=self.config.mqtt.topic_prefix
                )
                self._stats['mqtt_published'] += 1

        except Exception as e:
            logger.error(f"Error processing inverter data: {e}", exc_info=True)

    def _stats_loop(self):
        """Periodically log statistics."""
        while self._running:
            time.sleep(300)  # Every 5 minutes
            uptime = int(time.time() - self._stats['start_time'])
            logger.info(
                f"📈 Stats: uptime={uptime}s | "
                f"packets={self._stats['packets_received']} | "
                f"mqtt={self._stats['mqtt_published']} | "
                f"inverters={list(self._stats['inverters_seen'])}"
            )

    def stop(self):
        """Stop the bridge."""
        logger.info("Stopping growattslawek...")
        self._running = False

        if self._growatt_server:
            self._growatt_server.stop()

        if self._mqtt_client:
            self._mqtt_client.disconnect()

        logger.info("✅ growattslawek stopped")


def signal_handler(sig, frame):
    """Handle shutdown signals."""
    logger.info(f"Received signal {sig}, shutting down...")
    sys.exit(0)


if __name__ == "__main__":
    # Load config first to get log level
    config = load_config()
    setup_logging(config.log_level)
    logger = logging.getLogger(__name__)

    # Register signal handlers
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    # Start application
    bridge = GrowattBridge()
    bridge.start()