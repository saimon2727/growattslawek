import json
import logging
from typing import Dict, Any

logger = logging.getLogger(__name__)


class HomeAssistantDiscovery:
    """
    Generate Home Assistant MQTT Discovery messages.
    Automatically creates sensors in HA.
    """

    SENSORS = [
        {
            "name": "PV Power Total",
            "key": "ppv",
            "unit": "W",
            "device_class": "power",
            "state_class": "measurement",
            "icon": "mdi:solar-power",
        },
        {
            "name": "PV1 Power",
            "key": "ppv1",
            "unit": "W",
            "device_class": "power",
            "state_class": "measurement",
            "icon": "mdi:solar-panel",
        },
        {
            "name": "PV2 Power",
            "key": "ppv2",
            "unit": "W",
            "device_class": "power",
            "state_class": "measurement",
            "icon": "mdi:solar-panel",
        },
        {
            "name": "PV1 Voltage",
            "key": "vpv1",
            "unit": "V",
            "device_class": "voltage",
            "state_class": "measurement",
            "icon": "mdi:flash",
        },
        {
            "name": "PV2 Voltage",
            "key": "vpv2",
            "unit": "V",
            "device_class": "voltage",
            "state_class": "measurement",
            "icon": "mdi:flash",
        },
        {
            "name": "PV1 Current",
            "key": "ipv1",
            "unit": "A",
            "device_class": "current",
            "state_class": "measurement",
            "icon": "mdi:current-dc",
        },
        {
            "name": "PV2 Current",
            "key": "ipv2",
            "unit": "A",
            "device_class": "current",
            "state_class": "measurement",
            "icon": "mdi:current-dc",
        },
        {
            "name": "AC Output Power",
            "key": "pac",
            "unit": "W",
            "device_class": "power",
            "state_class": "measurement",
            "icon": "mdi:transmission-tower",
        },
        {
            "name": "AC Voltage",
            "key": "vac1",
            "unit": "V",
            "device_class": "voltage",
            "state_class": "measurement",
            "icon": "mdi:flash",
        },
        {
            "name": "AC Current",
            "key": "iac1",
            "unit": "A",
            "device_class": "current",
            "state_class": "measurement",
            "icon": "mdi:current-ac",
        },
        {
            "name": "AC Frequency",
            "key": "fac1",
            "unit": "Hz",
            "device_class": "frequency",
            "state_class": "measurement",
            "icon": "mdi:sine-wave",
        },
        {
            "name": "Energy Today",
            "key": "energy_today",
            "unit": "kWh",
            "device_class": "energy",
            "state_class": "total_increasing",
            "icon": "mdi:solar-power",
        },
        {
            "name": "Energy Total",
            "key": "energy_total",
            "unit": "kWh",
            "device_class": "energy",
            "state_class": "total_increasing",
            "icon": "mdi:solar-power",
        },
        {
            "name": "Temperature",
            "key": "temperature",
            "unit": "°C",
            "device_class": "temperature",
            "state_class": "measurement",
            "icon": "mdi:thermometer",
        },
        {
            "name": "Status",
            "key": "status",
            "unit": None,
            "device_class": None,
            "state_class": None,
            "icon": "mdi:information",
        },
        {
            "name": "Battery SoC",
            "key": "battery_soc",
            "unit": "%",
            "device_class": "battery",
            "state_class": "measurement",
            "icon": "mdi:battery",
        },
        {
            "name": "Battery Voltage",
            "key": "battery_voltage",
            "unit": "V",
            "device_class": "voltage",
            "state_class": "measurement",
            "icon": "mdi:battery-charging",
        },
        {
            "name": "Battery Charge Power",
            "key": "battery_charge_power",
            "unit": "W",
            "device_class": "power",
            "state_class": "measurement",
            "icon": "mdi:battery-positive",
        },
        {
            "name": "Battery Discharge Power",
            "key": "battery_discharge_power",
            "unit": "W",
            "device_class": "power",
            "state_class": "measurement",
            "icon": "mdi:battery-negative",
        },
        {
            "name": "Load Power",
            "key": "load_power",
            "unit": "W",
            "device_class": "power",
            "state_class": "measurement",
            "icon": "mdi:home-lightning-bolt",
        },
        {
            "name": "Energy to Grid Today",
            "key": "e_to_grid_today",
            "unit": "kWh",
            "device_class": "energy",
            "state_class": "total_increasing",
            "icon": "mdi:transmission-tower-export",
        },
        {
            "name": "Energy to Grid Total",
            "key": "e_to_grid_total",
            "unit": "kWh",
            "device_class": "energy",
            "state_class": "total_increasing",
            "icon": "mdi:transmission-tower-export",
        },
        {
            "name": "Energy from Grid Today",
            "key": "e_from_grid_today",
            "unit": "kWh",
            "device_class": "energy",
            "state_class": "total_increasing",
            "icon": "mdi:transmission-tower-import",
        },
        {
            "name": "Energy from Grid Total",
            "key": "e_from_grid_total",
            "unit": "kWh",
            "device_class": "energy",
            "state_class": "total_increasing",
            "icon": "mdi:transmission-tower-import",
        },
    ]

    def __init__(self, mqtt_client, discovery_prefix: str, topic_prefix: str):
        self.mqtt = mqtt_client
        self.discovery_prefix = discovery_prefix
        self.topic_prefix = topic_prefix
        self._discovered_devices = set()

    def publish_discovery(self, inverter_serial: str, device_name: str = None):
        """Publish HA discovery messages for all sensors."""
        if inverter_serial in self._discovered_devices:
            return

        if not device_name:
            device_name = f"Growatt {inverter_serial}"

        device_info = {
            "identifiers": [f"growatt_{inverter_serial}"],
            "name": device_name,
            "manufacturer": "Growatt",
            "model": "Solar Inverter",
            "sw_version": "1.0.0",
            "via_device": "growattslawek"
        }

        state_topic = f"{self.topic_prefix}/{inverter_serial}/state"

        for sensor in self.SENSORS:
            sensor_id = f"growatt_{inverter_serial}_{sensor['key']}"
            config_topic = (
                f"{self.discovery_prefix}/sensor/"
                f"{sensor_id}/config"
            )

            config = {
                "unique_id": sensor_id,
                "name": f"{device_name} {sensor['name']}",
                "state_topic": state_topic,
                "value_template": f"{{{{ value_json.{sensor['key']} }}}}",
                "device": device_info,
                "availability_topic": f"{self.topic_prefix}/status",
                "payload_available": "online",
                "payload_not_available": "offline",
            }

            if sensor.get("unit"):
                config["unit_of_measurement"] = sensor["unit"]
            if sensor.get("device_class"):
                config["device_class"] = sensor["device_class"]
            if sensor.get("state_class"):
                config["state_class"] = sensor["state_class"]
            if sensor.get("icon"):
                config["icon"] = sensor["icon"]

            topic = config_topic
            payload = json.dumps(config)

            self.mqtt.publish(topic, payload, qos=1, retain=True)
            logger.debug(f"HA Discovery published: {sensor['name']} for {inverter_serial}")

        self._discovered_devices.add(inverter_serial)
        logger.info(
            f"✅ Published {len(self.SENSORS)} HA discovery sensors for inverter {inverter_serial}"
        )