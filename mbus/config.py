"""YAML-basierte Konfiguration für den M-Bus Service.

Lädt config.yaml und stellt typisierte Config-Objekte bereit.
Jeder Exporter (MySQL, InfluxDB, API, MQTT) hat ein enabled-Flag.
"""

import logging
from dataclasses import dataclass, field

import yaml

log = logging.getLogger(__name__)


def load_config(path):
    """Lade YAML-Konfiguration aus Datei und gib dict zurück."""
    with open(path) as f:
        config = yaml.safe_load(f)
    if config is None:
        config = {}
    return config


@dataclass
class MySQLConfig:
    enabled: bool = True
    host: str = "localhost"
    port: int = 3306
    user: str = "mbus"
    password: str = ""
    database: str = "mbus"


@dataclass
class InfluxConfig:
    enabled: bool = True
    host: str = "localhost"
    port: int = 8086
    database: str = "mbus"


@dataclass
class ApiConfig:
    enabled: bool = True
    url: str = ""
    secret: str = ""


@dataclass
class MqttConfig:
    enabled: bool = False
    broker: str = "localhost"
    port: int = 1883
    username: str = ""
    password: str = ""
    topic_prefix: str = "mbus"
    ha_discovery: bool = True
    ha_discovery_prefix: str = "homeassistant"


def get_mysql_config(config):
    """Parse MySQL-Sektion aus Config-dict."""
    section = config.get("mysql", {})
    return MySQLConfig(
        enabled=section.get("enabled", True),
        host=section.get("host", "localhost"),
        port=section.get("port", 3306),
        user=section.get("user", "mbus"),
        password=section.get("password", ""),
        database=section.get("database", "mbus"),
    )


def get_influx_config(config):
    """Parse InfluxDB-Sektion aus Config-dict."""
    section = config.get("influxdb", {})
    return InfluxConfig(
        enabled=section.get("enabled", True),
        host=section.get("host", "localhost"),
        port=section.get("port", 8086),
        database=section.get("database", "mbus"),
    )


def get_api_config(config):
    """Parse API-Sektion aus Config-dict."""
    section = config.get("api", {})
    return ApiConfig(
        enabled=section.get("enabled", True),
        url=section.get("url", ""),
        secret=section.get("secret", ""),
    )


def get_mqtt_config(config):
    """Parse MQTT-Sektion aus Config-dict."""
    section = config.get("mqtt", {})
    return MqttConfig(
        enabled=section.get("enabled", False),
        broker=section.get("broker", "localhost"),
        port=section.get("port", 1883),
        username=section.get("username", ""),
        password=section.get("password", ""),
        topic_prefix=section.get("topic_prefix", "mbus"),
        ha_discovery=section.get("ha_discovery", True),
        ha_discovery_prefix=section.get("ha_discovery_prefix", "homeassistant"),
    )
