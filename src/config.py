import os
import yaml
import logging
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class GrowattConfig:
    port: int = 5279
    forward_enabled: bool = True
    forward_host: str = "server.growatt.com"
    forward_port: int = 5279
    buffer_size: int = 4096


@dataclass
class MQTTConfig:
    host: str = "localhost"
    port: int = 1883
    username: Optional[str] = None
    password: Optional[str] = None
    client_id: str = "growattslawek"
    topic_prefix: str = "growatt"
    discovery_prefix: str = "homeassistant"
    keepalive: int = 60
    qos: int = 1
    retain: bool = True


@dataclass
class HAConfig:
    discovery_enabled: bool = True


@dataclass
class AppConfig:
    growatt: GrowattConfig = field(default_factory=GrowattConfig)
    mqtt: MQTTConfig = field(default_factory=MQTTConfig)
    ha: HAConfig = field(default_factory=HAConfig)
    log_level: str = "INFO"


def load_config() -> AppConfig:
    """Load configuration from environment variables and config file."""
    config = AppConfig()

    # Load from YAML if exists
    config_file = "/app/config/config.yaml"
    if os.path.exists(config_file):
        try:
            with open(config_file, 'r') as f:
                yaml_config = yaml.safe_load(f)
                if yaml_config:
                    _apply_yaml_config(config, yaml_config)
            logger.info(f"Loaded config from {config_file}")
        except Exception as e:
            logger.warning(f"Could not load config file: {e}")

    # Environment variables override YAML
    _apply_env_config(config)

    return config


def _apply_yaml_config(config: AppConfig, yaml_data: dict):
    """Apply YAML configuration."""
    if 'growatt' in yaml_data:
        g = yaml_data['growatt']
        config.growatt.port = g.get('port', config.growatt.port)
        config.growatt.forward_enabled = g.get('forward_enabled', config.growatt.forward_enabled)
        config.growatt.forward_host = g.get('forward_host', config.growatt.forward_host)
        config.growatt.forward_port = g.get('forward_port', config.growatt.forward_port)

    if 'mqtt' in yaml_data:
        m = yaml_data['mqtt']
        config.mqtt.host = m.get('host', config.mqtt.host)
        config.mqtt.port = m.get('port', config.mqtt.port)
        config.mqtt.username = m.get('username', config.mqtt.username)
        config.mqtt.password = m.get('password', config.mqtt.password)
        config.mqtt.client_id = m.get('client_id', config.mqtt.client_id)
        config.mqtt.topic_prefix = m.get('topic_prefix', config.mqtt.topic_prefix)
        config.mqtt.discovery_prefix = m.get('discovery_prefix', config.mqtt.discovery_prefix)

    if 'ha' in yaml_data:
        config.ha.discovery_enabled = yaml_data['ha'].get('discovery_enabled', True)

    if 'log_level' in yaml_data:
        config.log_level = yaml_data['log_level']


def _apply_env_config(config: AppConfig):
    """Apply environment variable configuration."""
    # Growatt
    if os.getenv('GROWATT_PORT'):
        config.growatt.port = int(os.getenv('GROWATT_PORT'))
    if os.getenv('GROWATT_FORWARD_ENABLED'):
        config.growatt.forward_enabled = os.getenv('GROWATT_FORWARD_ENABLED', '').lower() == 'true'
    if os.getenv('GROWATT_FORWARD_HOST'):
        config.growatt.forward_host = os.getenv('GROWATT_FORWARD_HOST')
    if os.getenv('GROWATT_FORWARD_PORT'):
        config.growatt.forward_port = int(os.getenv('GROWATT_FORWARD_PORT'))

    # MQTT
    if os.getenv('MQTT_HOST'):
        config.mqtt.host = os.getenv('MQTT_HOST')
    if os.getenv('MQTT_PORT'):
        config.mqtt.port = int(os.getenv('MQTT_PORT'))
    if os.getenv('MQTT_USERNAME'):
        config.mqtt.username = os.getenv('MQTT_USERNAME') or None
    if os.getenv('MQTT_PASSWORD'):
        config.mqtt.password = os.getenv('MQTT_PASSWORD') or None
    if os.getenv('MQTT_CLIENT_ID'):
        config.mqtt.client_id = os.getenv('MQTT_CLIENT_ID')
    if os.getenv('MQTT_TOPIC_PREFIX'):
        config.mqtt.topic_prefix = os.getenv('MQTT_TOPIC_PREFIX')
    if os.getenv('MQTT_DISCOVERY_PREFIX'):
        config.mqtt.discovery_prefix = os.getenv('MQTT_DISCOVERY_PREFIX')

    # HA
    if os.getenv('HA_DISCOVERY_ENABLED'):
        config.ha.discovery_enabled = os.getenv('HA_DISCOVERY_ENABLED', '').lower() == 'true'

    # App
    if os.getenv('LOG_LEVEL'):
        config.log_level = os.getenv('LOG_LEVEL', 'INFO')