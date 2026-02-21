"""InfluxDB 1.x Schreiber für M-Bus Zählerdaten."""

import logging

from influxdb import InfluxDBClient

log = logging.getLogger(__name__)


class InfluxStore:
    """InfluxDB 1.x Client zum Schreiben von Zählerdaten."""

    def __init__(self, host, port=8086, database="mbus"):
        self._client = InfluxDBClient(host=host, port=port, database=database)
        self._client.create_database(database)
        self._database = database
        log.info("InfluxDB verbunden: %s:%d/%s", host, port, database)

    def store_meter_data(self, data, haus=""):
        """Schreibe WMZ-Daten als Measurement 'wmz'."""
        point = {
            "measurement": "wmz",
            "tags": {
                "meter_id": str(data["meter_id"]),
                "haus": haus,
                "type": data.get("type", ""),
            },
            "fields": {
                "energy_kwh": int(data["energy_kwh"]),
                "volume_m3": int(data["volume_m3"]),
                "flow_temp": int(data["flow_temp"]),
                "return_temp": int(data["return_temp"]),
                "temp_diff": int(data["temp_diff"]),
                "power_100w": int(data["power_100w"]),
                "volume_flow": int(data["volume_flow"]),
                "operating_hours": int(data["operating_hours"]),
                "error_flags": int(data.get("error_flags", 0)),
            },
        }
        try:
            self._client.write_points([point], database=self._database)
            log.debug("InfluxDB wmz: meter_id=%s geschrieben", data["meter_id"])
        except Exception as e:
            log.error("InfluxDB wmz Fehler: %s", e)

    def store_warmwater_data(self, data, haus=""):
        """Schreibe Warmwasserzähler-Daten als Measurement 'warmwater'."""
        point = {
            "measurement": "warmwater",
            "tags": {
                "meter_id": str(data["meter_id"]),
                "haus": haus,
            },
            "fields": {
                "volume_m3": int(data["volume_m3"]),
                "access_number": int(data.get("access_number", 0)),
            },
        }
        try:
            self._client.write_points([point], database=self._database)
            log.debug("InfluxDB warmwater: meter_id=%s geschrieben", data["meter_id"])
        except Exception as e:
            log.error("InfluxDB warmwater Fehler: %s", e)

    def close(self):
        self._client.close()
