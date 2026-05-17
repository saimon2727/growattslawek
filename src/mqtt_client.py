import json
import logging
import threading
import time
from typing import Optional
import paho.mqtt.client as mqtt

from config import MQTTConfig

logger = logging.getLogger(__name__)


class MQTTClient:
    """MQTT client for publishing inverter data."""

    def __init__(self, config: MQTTConfig):
        self.config = config
        self._client: Optional[mqtt.Client] = None
        self._connected = False
        self._lock = threading.Lock()
        self._reconnect_delay = 5

    def connect(self):
        """Connect to MQTT broker."""
        self._client = mqtt.Client(
            client_id=self.config.client_id,
            clean_session=True,
            protocol=mqtt.MQTTv311
        )

        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect
        self._client.on_publish = self._on_publish

        if self.config.username:
            self._client.username_pw_set(
                self.config.username,
                self.config.password
            )

        # Set Last Will and Testament
        lwt_topic = f"{self.config.topic_prefix}/status"
        self._client.will_set(lwt_topic, "offline", qos=1, retain=True)

        logger.info(f"Connecting to MQTT broker {self.config.host}:{self.config.port}")

        try:
            self._client.connect(
                self.config.host,
                self.config.port,
                self.config.keepalive
            )
            self._client.loop_start()
        except Exception as e:
            logger.error(f"MQTT connection failed: {e}")
            self._start_reconnect_thread()

    def _on_connect(self, client, userdata, flags, rc):
        """Handle MQTT connection."""
        if rc == 0:
            self._connected = True
            logger.info("✅ Connected to MQTT broker")
            # Publish online status
            self.publish(
                f"{self.config.topic_prefix}/status",
                "online",
                retain=True
            )
        else:
            rc_codes = {
                1: "Incorrect protocol version",
                2: "Invalid client ID",
                3: "Server unavailable",
                4: "Bad username or password",
                5: "Not authorized"
            }
            logger.error(f"MQTT connection failed: {rc_codes.get(rc, f'Unknown error {rc}')}")
            self._connected = False

    def _on_disconnect(self, client, userdata, rc):
        """Handle MQTT disconnection."""
        self._connected = False
        if rc != 0:
            logger.warning(f"Unexpected MQTT disconnection (rc={rc}), reconnecting...")
            self._start_reconnect_thread()

    def _on_publish(self, client, userdata, mid):
        """Handle successful publish."""
        logger.debug(f"MQTT message published (mid={mid})")

    def _start_reconnect_thread(self):
        """Start background reconnect thread."""
        thread = threading.Thread(
            target=self._reconnect_loop,
            daemon=True,
            name="mqtt-reconnect"
        )
        thread.start()

    def _reconnect_loop(self):
        """Attempt to reconnect to MQTT broker."""
        while not self._connected:
            logger.info(f"Reconnecting to MQTT in {self._reconnect_delay}s...")
            time.sleep(self._reconnect_delay)
            try:
                self._client.reconnect()
                self._reconnect_delay = 5
                break
            except Exception as e:
                logger.error(f"Reconnect failed: {e}")
                self._reconnect_delay = min(self._reconnect_delay * 2, 60)

    def publish(self, topic: str, payload, qos: int = None, retain: bool = None) -> bool:
        """Publish message to MQTT topic."""
        if not self._client:
            return False

        if qos is None:
            qos = self.config.qos
        if retain is None:
            retain = self.config.retain

        if isinstance(payload, dict):
            payload = json.dumps(payload)
        elif not isinstance(payload, str):
            payload = str(payload)

        try:
            result = self._client.publish(topic, payload, qos=qos, retain=retain)
            if result.rc == mqtt.MQTT_ERR_SUCCESS:
                logger.debug(f"Published to {topic}: {payload[:100]}")
                return True
            else:
                logger.warning(f"Publish failed to {topic}: rc={result.rc}")
                return False
        except Exception as e:
            logger.error(f"Error publishing to {topic}: {e}")
            return False

    def publish_inverter_data(self, inverter_data, topic_prefix: str):
        """Publish all inverter data fields."""
        base_topic = f"{topic_prefix}/{inverter_data.serial_number}"

        # Publish as complete JSON
        full_data = {
            "serial_number": inverter_data.serial_number,
            "inverter_serial": inverter_data.inverter_serial,
            "status": inverter_data.status,
            "ppv": inverter_data.ppv,
            "ppv1": inverter_data.ppv1,
            "ppv2": inverter_data.ppv2,
            "vpv1": inverter_data.vpv1,
            "ipv1": inverter_data.ipv1,
            "vpv2": inverter_data.vpv2,
            "ipv2": inverter_data.ipv2,
            "pac": inverter_data.pac,
            "vac1": inverter_data.vac1,
            "iac1": inverter_data.iac1,
            "fac1": inverter_data.fac1,
            "energy_today": inverter_data.energy_today,
            "energy_total": inverter_data.energy_total,
            "temperature": inverter_data.temperature,
            "battery_soc": inverter_data.battery_soc,
            "battery_voltage": inverter_data.battery_voltage,
            "battery_charge_power": inverter_data.battery_charge_power,
            "battery_discharge_power": inverter_data.battery_discharge_power,
            "load_power": inverter_data.load_power,
            "e_to_grid_today": inverter_data.e_to_grid_today,
            "e_to_grid_total": inverter_data.e_to_grid_total,
            "e_from_grid_today": inverter_data.e_from_grid_today,
            "e_from_grid_total": inverter_data.e_from_grid_total,
        }

        # Publish complete JSON
        self.publish(f"{base_topic}/state", full_data)

        # Publish individual topics
        individual_topics = {
            "ppv": inverter_data.ppv,
            "pac": inverter_data.pac,
            "vpv1": inverter_data.vpv1,
            "vpv2": inverter_data.vpv2,
            "vac1": inverter_data.vac1,
            "fac1": inverter_data.fac1,
            "energy_today": inverter_data.energy_today,
            "energy_total": inverter_data.energy_total,
            "temperature": inverter_data.temperature,
            "status": inverter_data.status,
            "battery_soc": inverter_data.battery_soc,
            "load_power": inverter_data.load_power,
        }

        for key, value in individual_topics.items():
            self.publish(f"{base_topic}/{key}", str(value))

    @property
    def is_connected(self) -> bool:
        return self._connected

    def disconnect(self):
        """Disconnect from MQTT broker."""
        if self._client:
            self.publish(
                f"{self.config.topic_prefix}/status",
                "offline",
                retain=True
            )
            self._client.loop_stop()
            self._client.disconnect()
            logger.info("MQTT disconnected")