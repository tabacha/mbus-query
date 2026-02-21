"""Tests für mbus.influx_store — InfluxDB-Schreiber mit gemocktem Client."""

from unittest.mock import patch, MagicMock

import pytest

from mbus.influx_store import InfluxStore


def _wmz_data():
    return {
        "meter_id": 11367181,
        "type": "zri",
        "energy_kwh": 4056,
        "volume_m3": 373621,
        "flow_temp": 3838,
        "return_temp": 3631,
        "temp_diff": 207,
        "power_100w": 0,
        "volume_flow": 9,
        "operating_hours": 11375,
        "error_flags": 0,
    }


def _acw_data():
    return {
        "meter_id": 25200151,
        "access_number": 173,
        "volume_m3": 17957,
    }


@pytest.fixture
def mock_influx():
    with patch("mbus.influx_store.InfluxDBClient") as MockClient:
        client = MagicMock()
        MockClient.return_value = client
        yield MockClient, client


class TestInfluxStoreInit:

    def test_connects_on_init(self, mock_influx):
        MockClient, client = mock_influx
        store = InfluxStore("influxhost", 8086, "testdb")
        MockClient.assert_called_once_with(host="influxhost", port=8086, database="testdb")

    def test_creates_database(self, mock_influx):
        MockClient, client = mock_influx
        store = InfluxStore("h", 8086, "mydb")
        client.create_database.assert_called_once_with("mydb")


class TestInfluxStoreWrite:

    def test_store_meter_data(self, mock_influx):
        MockClient, client = mock_influx
        store = InfluxStore("h", 8086, "db")

        store.store_meter_data(_wmz_data(), haus="haus5")

        client.write_points.assert_called_once()
        points = client.write_points.call_args[0][0]
        assert len(points) == 1
        p = points[0]
        assert p["measurement"] == "wmz"
        assert p["tags"]["meter_id"] == "11367181"
        assert p["tags"]["haus"] == "haus5"
        assert p["tags"]["type"] == "zri"
        assert p["fields"]["energy_kwh"] == 4056
        assert p["fields"]["volume_m3"] == 373621
        assert p["fields"]["operating_hours"] == 11375

    def test_store_warmwater_data(self, mock_influx):
        MockClient, client = mock_influx
        store = InfluxStore("h", 8086, "db")

        store.store_warmwater_data(_acw_data(), haus="haus7")

        client.write_points.assert_called_once()
        points = client.write_points.call_args[0][0]
        p = points[0]
        assert p["measurement"] == "warmwater"
        assert p["tags"]["meter_id"] == "25200151"
        assert p["tags"]["haus"] == "haus7"
        assert p["fields"]["volume_m3"] == 17957
        assert p["fields"]["access_number"] == 173

    def test_store_meter_default_haus(self, mock_influx):
        MockClient, client = mock_influx
        store = InfluxStore("h", 8086, "db")
        store.store_meter_data(_wmz_data())
        points = client.write_points.call_args[0][0]
        assert points[0]["tags"]["haus"] == ""

    def test_write_error_handled(self, mock_influx):
        MockClient, client = mock_influx
        store = InfluxStore("h", 8086, "db")
        client.write_points.side_effect = Exception("connection refused")
        # Darf keinen Fehler werfen
        store.store_meter_data(_wmz_data())

    def test_warmwater_write_error_handled(self, mock_influx):
        MockClient, client = mock_influx
        store = InfluxStore("h", 8086, "db")
        client.write_points.side_effect = Exception("timeout")
        store.store_warmwater_data(_acw_data())


class TestInfluxStoreClose:

    def test_close(self, mock_influx):
        MockClient, client = mock_influx
        store = InfluxStore("h", 8086, "db")
        store.close()
        client.close.assert_called_once()
