"""API-Push beim ersten Tageswert.

Ersetzt den bisherigen täglichen Cron-Export (mbus-meter-export.sh).
Statt alle 60 Tage rückwirkend zu exportieren, wird beim ersten
Tageswert jedes Zählers ein Push ausgelöst.
"""

import logging
from datetime import date

import requests

log = logging.getLogger(__name__)


class ApiExporter:
    """Tracked welche Zähler heute schon gepusht wurden und exportiert bei Bedarf."""

    def __init__(self, url, secret):
        self._url = url
        self._secret = secret
        # {meter_id: date} — trackt ob heute schon gepusht
        self._pushed_today = {}

    def push_if_first_today(self, data):
        """Pushe Daten an API wenn heute noch kein Push für diesen Zähler war."""
        meter_id = str(data["meter_id"])
        today = date.today()

        # Prüfe ob schon gepusht
        last_push = self._pushed_today.get(meter_id)
        if last_push == today:
            return

        meter_type = data.get("type", "")
        if meter_type in ("zri", "itr"):
            payload = self._build_wmz_payload(data)
        elif meter_type == "acw":
            payload = self._build_warmwater_payload(data)
        else:
            log.warning("Unbekannter Zählertyp für API-Export: %s", meter_type)
            return

        try:
            resp = requests.post(
                self._url,
                json=payload,
                headers={
                    "Authorization": f"Bearer {self._secret}",
                    "Content-Type": "application/json",
                },
                timeout=30,
            )
            if resp.ok:
                self._pushed_today[meter_id] = today
                log.info("API-Push erfolgreich: meter_id=%s (%s)", meter_id, meter_type)
            else:
                log.error("API-Push fehlgeschlagen: %s %s", resp.status_code, resp.text)
        except Exception as e:
            log.error("API-Push Fehler für meter_id=%s: %s", meter_id, e)

    def _build_wmz_payload(self, data):
        """Baue JSON-Payload für WMZ-Daten."""
        return [{
            "meter_id": int(data["meter_id"]),
            "energy_kwh": int(data["energy_kwh"]),
            "volume_m3": int(data["volume_m3"]),
            "flow_temp": int(data["flow_temp"]),
            "return_temp": int(data["return_temp"]),
            "temp_diff": int(data["temp_diff"]),
            "power_100w": int(data["power_100w"]),
            "volume_flow": int(data["volume_flow"]),
            "timestamp_meter": data.get("timestamp_meter", ""),
            "operating_hours": int(data["operating_hours"]),
            "error_flags": int(data.get("error_flags", 0)),
            "timestamp_start": data["timestamp_start"],
            "timestamp_stop": data["timestamp_stop"],
        }]

    def _build_warmwater_payload(self, data):
        """Baue JSON-Payload für Warmwasserzähler-Daten."""
        return [{
            "meter_id": int(data["meter_id"]),
            "access_number": int(data.get("access_number", 0)),
            "volume_m3": int(data["volume_m3"]),
            "timestamp_meter": data.get("timestamp_meter", ""),
        }]
