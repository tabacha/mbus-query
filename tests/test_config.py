"""Tests für mbus.config — YAML-Config-Laden und Getter-Funktionen."""

import os
import tempfile

from mbus.config import (
    load_config,
    get_mysql_config, get_influx_config, get_api_config, get_mqtt_config,
    MySQLConfig, InfluxConfig, ApiConfig, MqttConfig,
)


class TestLoadConfig:

    def test_load_yaml(self, tmp_path):
        f = tmp_path / "test.yaml"
        f.write_text("mysql:\n  host: db.local\n  port: 3307\n")
        config = load_config(str(f))
        assert config["mysql"]["host"] == "db.local"
        assert config["mysql"]["port"] == 3307

    def test_load_empty_yaml(self, tmp_path):
        f = tmp_path / "empty.yaml"
        f.write_text("")
        config = load_config(str(f))
        assert config == {}

    def test_load_meters_list(self, tmp_path):
        f = tmp_path / "test.yaml"
        f.write_text("meters:\n  - name: a\n    host: h1\n  - name: b\n    host: h2\n")
        config = load_config(str(f))
        assert len(config["meters"]) == 2
        assert config["meters"][0]["name"] == "a"


class TestGetMySQLConfig:

    def test_full_config(self):
        config = {"mysql": {
            "enabled": False, "host": "db", "port": 3307,
            "user": "u", "password": "p", "database": "d",
        }}
        cfg = get_mysql_config(config)
        assert cfg.enabled is False
        assert cfg.host == "db"
        assert cfg.port == 3307
        assert cfg.user == "u"
        assert cfg.password == "p"
        assert cfg.database == "d"

    def test_defaults(self):
        cfg = get_mysql_config({})
        assert cfg.enabled is True
        assert cfg.host == "localhost"
        assert cfg.port == 3306
        assert cfg.user == "mbus"
        assert cfg.database == "mbus"

    def test_partial_config(self):
        cfg = get_mysql_config({"mysql": {"host": "custom"}})
        assert cfg.host == "custom"
        assert cfg.port == 3306  # Default


class TestGetInfluxConfig:

    def test_full_config(self):
        config = {"influxdb": {"enabled": False, "host": "influx", "port": 8087, "database": "mydb"}}
        cfg = get_influx_config(config)
        assert cfg.enabled is False
        assert cfg.host == "influx"
        assert cfg.port == 8087
        assert cfg.database == "mydb"

    def test_defaults(self):
        cfg = get_influx_config({})
        assert cfg.enabled is True
        assert cfg.host == "localhost"
        assert cfg.port == 8086
        assert cfg.database == "mbus"


class TestGetApiConfig:

    def test_full_config(self):
        config = {"api": {"enabled": False, "url": "https://example.com", "secret": "s3cr3t"}}
        cfg = get_api_config(config)
        assert cfg.enabled is False
        assert cfg.url == "https://example.com"
        assert cfg.secret == "s3cr3t"

    def test_defaults(self):
        cfg = get_api_config({})
        assert cfg.enabled is True
        assert cfg.url == ""
        assert cfg.secret == ""


class TestGetMqttConfig:

    def test_full_config(self):
        config = {"mqtt": {
            "enabled": True, "broker": "mqtt.local", "port": 8883,
            "username": "user", "password": "pass",
            "topic_prefix": "myprefix",
            "ha_discovery": False, "ha_discovery_prefix": "hass",
        }}
        cfg = get_mqtt_config(config)
        assert cfg.enabled is True
        assert cfg.broker == "mqtt.local"
        assert cfg.port == 8883
        assert cfg.username == "user"
        assert cfg.password == "pass"
        assert cfg.topic_prefix == "myprefix"
        assert cfg.ha_discovery is False
        assert cfg.ha_discovery_prefix == "hass"

    def test_defaults(self):
        cfg = get_mqtt_config({})
        assert cfg.enabled is False
        assert cfg.broker == "localhost"
        assert cfg.port == 1883
        assert cfg.username == ""
        assert cfg.topic_prefix == "mbus"
        assert cfg.ha_discovery is True
        assert cfg.ha_discovery_prefix == "homeassistant"
