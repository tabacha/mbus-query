"""Tests für mbus.api_export — Daily-Push-Tracking und Payload-Bau."""

from datetime import date
from unittest.mock import patch, MagicMock

from mbus.api_export import ApiExporter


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
        "timestamp_meter": "2026-02-20 17:05:26",
        "operating_hours": 11375,
        "error_flags": 0,
        "timestamp_start": "2026-02-20 17:05:26",
        "timestamp_stop": "2026-02-20 17:05:26",
    }


def _acw_data():
    return {
        "meter_id": 25200151,
        "type": "acw",
        "access_number": 173,
        "volume_m3": 17957,
        "timestamp_meter": "2026-02-20 17:05:36",
    }


class TestApiExporterTracking:

    @patch("mbus.api_export.requests.post")
    def test_first_push_today(self, mock_post):
        mock_post.return_value = MagicMock(ok=True)
        api = ApiExporter("http://example.com/api", "secret123")

        api.push_if_first_today(_wmz_data())
        assert mock_post.call_count == 1

    @patch("mbus.api_export.requests.post")
    def test_no_duplicate_push_same_day(self, mock_post):
        mock_post.return_value = MagicMock(ok=True)
        api = ApiExporter("http://example.com/api", "secret123")

        api.push_if_first_today(_wmz_data())
        api.push_if_first_today(_wmz_data())
        # Nur einmal gepusht
        assert mock_post.call_count == 1

    @patch("mbus.api_export.requests.post")
    def test_different_meters_push_separately(self, mock_post):
        mock_post.return_value = MagicMock(ok=True)
        api = ApiExporter("http://example.com/api", "secret123")

        api.push_if_first_today(_wmz_data())
        api.push_if_first_today(_acw_data())
        assert mock_post.call_count == 2

    @patch("mbus.api_export.requests.post")
    def test_push_again_next_day(self, mock_post):
        mock_post.return_value = MagicMock(ok=True)
        api = ApiExporter("http://example.com/api", "secret123")

        api.push_if_first_today(_wmz_data())
        # Simuliere: gestern gepusht
        api._pushed_today["11367181"] = date(2020, 1, 1)
        api.push_if_first_today(_wmz_data())
        assert mock_post.call_count == 2

    @patch("mbus.api_export.requests.post")
    def test_failed_push_not_marked(self, mock_post):
        mock_post.return_value = MagicMock(ok=False, status_code=500, text="Error")
        api = ApiExporter("http://example.com/api", "secret123")

        api.push_if_first_today(_wmz_data())
        # Fehlgeschlagen → nicht als gepusht markiert
        assert "11367181" not in api._pushed_today

    @patch("mbus.api_export.requests.post")
    def test_exception_not_marked(self, mock_post):
        mock_post.side_effect = ConnectionError("timeout")
        api = ApiExporter("http://example.com/api", "secret123")

        api.push_if_first_today(_wmz_data())
        assert "11367181" not in api._pushed_today

    def test_unknown_type_skipped(self):
        api = ApiExporter("http://example.com/api", "secret123")
        data = {"meter_id": 1, "type": "unknown"}
        # Darf keinen Fehler werfen
        api.push_if_first_today(data)


class TestApiExporterPayload:

    @patch("mbus.api_export.requests.post")
    def test_wmz_payload_structure(self, mock_post):
        mock_post.return_value = MagicMock(ok=True)
        api = ApiExporter("http://example.com/api", "secret123")

        api.push_if_first_today(_wmz_data())
        _, kwargs = mock_post.call_args
        payload = kwargs["json"]

        assert isinstance(payload, list)
        assert len(payload) == 1
        p = payload[0]
        assert p["meter_id"] == 11367181
        assert p["energy_kwh"] == 4056
        assert p["volume_m3"] == 373621
        assert p["operating_hours"] == 11375

    @patch("mbus.api_export.requests.post")
    def test_acw_payload_structure(self, mock_post):
        mock_post.return_value = MagicMock(ok=True)
        api = ApiExporter("http://example.com/api", "secret123")

        api.push_if_first_today(_acw_data())
        _, kwargs = mock_post.call_args
        payload = kwargs["json"]

        assert isinstance(payload, list)
        p = payload[0]
        assert p["meter_id"] == 25200151
        assert p["access_number"] == 173
        assert p["volume_m3"] == 17957

    @patch("mbus.api_export.requests.post")
    def test_auth_header(self, mock_post):
        mock_post.return_value = MagicMock(ok=True)
        api = ApiExporter("http://example.com/api", "mysecret")

        api.push_if_first_today(_wmz_data())
        _, kwargs = mock_post.call_args
        assert kwargs["headers"]["Authorization"] == "Bearer mysecret"
