"""MQTT-Export mit Home Assistant Auto-Discovery.

Publiziert Zählerdaten per MQTT und konfiguriert automatisch
Home Assistant Sensoren über das MQTT Discovery Protokoll.
"""

import json
import logging

import paho.mqtt.client as mqtt

log = logging.getLogger(__name__)

# WMZ-Sensor-Definitionen: (mqtt_key, name, unit, device_class, state_class, divisor)
_WMZ_SENSORS = [
    ("energy_kwh", "Energie", "kWh", "energy", "total_increasing", 1),
    ("volume", "Volumen", "m\u00b3", "volume", "total_increasing", 1000),
    ("flow_temp", "Vorlauftemperatur", "\u00b0C", "temperature", "measurement", 100),
    ("return_temp", "R\u00fccklauftemperatur", "\u00b0C", "temperature", "measurement", 100),
    ("temp_diff", "Temperaturdifferenz", "\u00b0C", "temperature", "measurement", 100),
    ("power", "Leistung", "W", "power", "measurement", 0.01),
    ("volume_flow", "Volumenstrom", "m\u00b3/h", None, "measurement", 1000),
]

# ACW-Sensor-Definitionen
_ACW_SENSORS = [
    ("volume", "Volumen", "m\u00b3", "volume", "total_increasing", 1000),
]

# MQTT-Key → interner Data-Key (nur wo abweichend)
_DATA_KEY_MAP = {"volume": "volume_m3", "power": "power_100w"}


class MqttExporter:
    """MQTT-Client der Zählerdaten publiziert und HA Discovery konfiguriert."""

    def __init__(self, broker, port=1883, username="", password="",
                 topic_prefix="mbus", ha_discovery=True,
                 ha_discovery_prefix="homeassistant"):
        self._topic_prefix = topic_prefix
        self._ha_discovery = ha_discovery
        self._ha_discovery_prefix = ha_discovery_prefix
        self._discovered = set()  # Bereits konfigurierte Zähler

        self._client = mqtt.Client(client_id="mbus-service")
        if username:
            self._client.username_pw_set(username, password)

        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect

        try:
            self._client.connect(broker, port, keepalive=60)
            self._client.loop_start()
            log.info("MQTT verbunden: %s:%d", broker, port)
        except Exception as e:
            log.error("MQTT Verbindungsfehler: %s", e)
            raise

    def _on_connect(self, client, userdata, flags, rc):
        if rc == 0:
            log.info("MQTT verbunden (rc=%d)", rc)
        else:
            log.error("MQTT Verbindung fehlgeschlagen (rc=%d)", rc)

    def _on_disconnect(self, client, userdata, rc):
        if rc != 0:
            log.warning("MQTT unerwartet getrennt (rc=%d)", rc)

    def _publish_discovery(self, meter_name, display_name, haus, sensors):
        """Sende HA MQTT Discovery Config für einen Zähler."""
        device = {
            "identifiers": [f"mbus_{meter_name}"],
            "name": display_name,
            "manufacturer": "M-Bus",
            "model": "Zähler",
        }

        for key, name, unit, device_class, state_class, _ in sensors:
            unique_id = f"mbus_{meter_name}_{key}"
            state_topic = f"{self._topic_prefix}/{meter_name}/state"
            config_topic = f"{self._ha_discovery_prefix}/sensor/{unique_id}/config"

            payload = {
                "name": name,
                "unique_id": unique_id,
                "state_topic": state_topic,
                "value_template": "{{ value_json." + key + " }}",
                "unit_of_measurement": unit,
                "state_class": state_class,
                "device": device,
            }
            if device_class:
                payload["device_class"] = device_class

            self._client.publish(config_topic, json.dumps(payload), retain=True)

        log.info("HA Discovery gesendet für %s (%d Sensoren)", meter_name, len(sensors))

    def _convert_values(self, data, sensors):
        """Konvertiere interne Integer-Einheiten in menschenlesbare Werte."""
        result = {}
        for mqtt_key, _, _, _, _, divisor in sensors:
            data_key = _DATA_KEY_MAP.get(mqtt_key, mqtt_key)
            raw = data.get(data_key)
            if raw is not None:
                result[mqtt_key] = round(int(raw) / divisor, 3)
        return result

    def store_meter_data(self, data, meter_name, display_name, haus):
        """Publiziere WMZ-Daten (ZRI/ITR) per MQTT."""
        if self._ha_discovery and meter_name not in self._discovered:
            self._publish_discovery(meter_name, display_name, haus, _WMZ_SENSORS)
            self._discovered.add(meter_name)

        values = self._convert_values(data, _WMZ_SENSORS)
        topic = f"{self._topic_prefix}/{meter_name}/state"
        self._client.publish(topic, json.dumps(values), retain=True)
        log.debug("MQTT WMZ publiziert: %s", meter_name)

    def store_warmwater_data(self, data, meter_name, display_name, haus):
        """Publiziere Warmwasserzähler-Daten per MQTT."""
        if self._ha_discovery and meter_name not in self._discovered:
            self._publish_discovery(meter_name, display_name, haus, _ACW_SENSORS)
            self._discovered.add(meter_name)

        values = self._convert_values(data, _ACW_SENSORS)
        topic = f"{self._topic_prefix}/{meter_name}/state"
        self._client.publish(topic, json.dumps(values), retain=True)
        log.debug("MQTT ACW publiziert: %s", meter_name)

    def close(self):
        """MQTT-Verbindung trennen."""
        self._client.loop_stop()
        self._client.disconnect()
        log.info("MQTT getrennt")
