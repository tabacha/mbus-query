"""Tests für mbus.mqtt_export — MQTT-Export mit HA Discovery."""

import json
from unittest.mock import MagicMock, patch, call

import pytest

from mbus.mqtt_export import MqttExporter, _WMZ_SENSORS, _ACW_SENSORS


@pytest.fixture
def mqtt_exp():
    """MqttExporter mit gemocktem paho-Client."""
    with patch("mbus.mqtt_export.mqtt.Client") as MockClient:
        mock_client = MagicMock()
        MockClient.return_value = mock_client
        exp = MqttExporter(broker="localhost", port=1883)
        mock_client.connect.assert_called_once_with("localhost", 1883, keepalive=60)
        mock_client.loop_start.assert_called_once()
        yield exp, mock_client


class TestMqttExporterConnect:

    def test_connect_with_auth(self):
        with patch("mbus.mqtt_export.mqtt.Client") as MockClient:
            mock_client = MagicMock()
            MockClient.return_value = mock_client
            exp = MqttExporter(broker="mqtt.local", port=8883,
                               username="user", password="pass")
            mock_client.username_pw_set.assert_called_once_with("user", "pass")

    def test_connect_without_auth(self, mqtt_exp):
        _, mock_client = mqtt_exp
        mock_client.username_pw_set.assert_not_called()

    def test_connect_error(self):
        with patch("mbus.mqtt_export.mqtt.Client") as MockClient:
            mock_client = MagicMock()
            MockClient.return_value = mock_client
            mock_client.connect.side_effect = ConnectionRefusedError("refused")
            with pytest.raises(ConnectionRefusedError):
                MqttExporter(broker="bad-host")


class TestStoreMeterData:

    def test_publishes_state(self, mqtt_exp):
        exp, mock_client = mqtt_exp
        data = {
            "energy_kwh": 12345, "volume_m3": 6789,
            "flow_temp": 5520, "return_temp": 3210,
            "temp_diff": 2310, "power_100w": 4200,
            "volume_flow": 1500,
        }
        exp.store_meter_data(data, "test_zri_1", "Heizung EG", "haus5")

        # Finde den State-Publish (nicht Discovery)
        state_calls = [c for c in mock_client.publish.call_args_list
                       if c[0][0] == "mbus/test_zri_1/state"]
        assert len(state_calls) == 1
        payload = json.loads(state_calls[0][0][1])
        assert payload["energy_kwh"] == 12345.0
        assert payload["volume_m3"] == 6.789
        assert payload["flow_temp"] == 55.2
        assert payload["return_temp"] == 32.1
        assert payload["power_100w"] == 420000.0
        assert payload["volume_flow"] == 1.5

    def test_retain_flag(self, mqtt_exp):
        exp, mock_client = mqtt_exp
        data = {"energy_kwh": 100, "volume_m3": 200, "flow_temp": 300,
                "return_temp": 200, "temp_diff": 100, "power_100w": 50,
                "volume_flow": 10}
        exp.store_meter_data(data, "m1", "M1", "h1")

        state_calls = [c for c in mock_client.publish.call_args_list
                       if c[0][0] == "mbus/m1/state"]
        assert state_calls[0][1]["retain"] is True

    def test_discovery_sent_once(self, mqtt_exp):
        exp, mock_client = mqtt_exp
        data = {"energy_kwh": 1, "volume_m3": 2, "flow_temp": 3,
                "return_temp": 4, "temp_diff": 5, "power_100w": 6,
                "volume_flow": 7}
        exp.store_meter_data(data, "m1", "M1", "h1")
        exp.store_meter_data(data, "m1", "M1", "h1")

        # Discovery: 7 Sensoren, nur einmal
        disc_calls = [c for c in mock_client.publish.call_args_list
                      if "config" in c[0][0]]
        assert len(disc_calls) == 7  # 7 WMZ-Sensoren, nicht 14


class TestStoreWarmwaterData:

    def test_publishes_state(self, mqtt_exp):
        exp, mock_client = mqtt_exp
        data = {"volume_m3": 123456}
        exp.store_warmwater_data(data, "test_acw_1", "Warmwasser EG", "haus5")

        state_calls = [c for c in mock_client.publish.call_args_list
                       if c[0][0] == "mbus/test_acw_1/state"]
        assert len(state_calls) == 1
        payload = json.loads(state_calls[0][0][1])
        assert payload["volume_m3"] == 123.456

    def test_discovery_acw(self, mqtt_exp):
        exp, mock_client = mqtt_exp
        data = {"volume_m3": 100}
        exp.store_warmwater_data(data, "acw1", "WW1", "h1")

        disc_calls = [c for c in mock_client.publish.call_args_list
                      if "config" in c[0][0]]
        assert len(disc_calls) == 1  # 1 ACW-Sensor


class TestDiscoveryPayload:

    def test_discovery_contains_device(self, mqtt_exp):
        exp, mock_client = mqtt_exp
        data = {"volume_m3": 100}
        exp.store_warmwater_data(data, "acw1", "Warmwasser EG", "haus5")

        disc_calls = [c for c in mock_client.publish.call_args_list
                      if "config" in c[0][0]]
        payload = json.loads(disc_calls[0][0][1])
        assert payload["device"]["name"] == "Warmwasser EG"
        assert "mbus_acw1" in payload["device"]["identifiers"]
        assert payload["unique_id"] == "mbus_acw1_volume_m3"
        assert payload["state_topic"] == "mbus/acw1/state"

    def test_no_discovery_when_disabled(self):
        with patch("mbus.mqtt_export.mqtt.Client") as MockClient:
            mock_client = MagicMock()
            MockClient.return_value = mock_client
            exp = MqttExporter(broker="localhost", ha_discovery=False)

            data = {"volume_m3": 100}
            exp.store_warmwater_data(data, "acw1", "WW1", "h1")

            # Kein Discovery-Publish, nur State
            disc_calls = [c for c in mock_client.publish.call_args_list
                          if "config" in c[0][0]]
            assert len(disc_calls) == 0


class TestClose:

    def test_close(self, mqtt_exp):
        exp, mock_client = mqtt_exp
        exp.close()
        mock_client.loop_stop.assert_called_once()
        mock_client.disconnect.assert_called_once()
