"""Scheduling-Logik für M-Bus Zähler-Abfragen.

Verwaltet Intervalle pro Zähler und trackt letzte Abrufzeitpunkte.
Zähler am gleichen Gateway werden sequenziell abgefragt (M-Bus = Bus).
"""

import logging
import time
from dataclasses import dataclass
from typing import Optional

log = logging.getLogger(__name__)


@dataclass
class MeterConfig:
    """Konfiguration eines einzelnen Zählers."""
    name: str
    host: str
    port: int
    address: int
    interval_seconds: int
    meter_type: Optional[str] = None  # "zri", "itr", "acw" — None = Auto-Detection
    haus: str = ""
    display_name: str = ""


def parse_interval(interval_str):
    """Parse Intervall-String wie '1min', '2h', '30s' in Sekunden."""
    interval_str = interval_str.strip().lower()
    if interval_str.endswith("min"):
        return int(interval_str[:-3]) * 60
    elif interval_str.endswith("h"):
        return int(interval_str[:-1]) * 3600
    elif interval_str.endswith("s"):
        return int(interval_str[:-1])
    else:
        return int(interval_str)


def load_meters(config):
    """Lade Zähler-Konfigurationen aus config-dict.

    Erwartet config["meters"] als Liste von dicts mit name, host, port, address, interval.
    """
    meters = []
    for entry in config.get("meters", []):
        name = entry.get("name", "")
        try:
            meter = MeterConfig(
                name=name,
                host=entry["host"],
                port=int(entry["port"]),
                address=int(entry["address"]),
                interval_seconds=parse_interval(str(entry["interval"])),
                meter_type=entry.get("type"),
                haus=entry.get("haus", ""),
                display_name=entry.get("display_name", "") or name,
            )
            meters.append(meter)
            log.info("Zähler geladen: %s (%s) @ %s:%d addr=%d alle %ds",
                     meter.name, meter.meter_type or "auto", meter.host,
                     meter.port, meter.address, meter.interval_seconds)
        except Exception as e:
            log.error("Fehler beim Laden von Zähler %s: %s", name, e)
    return meters


class Scheduler:
    """Scheduler der trackt, wann jeder Zähler zuletzt abgefragt wurde."""

    def __init__(self, meters):
        self.meters = meters
        # Letzter erfolgreicher Abruf pro Zähler (monotonic time)
        self._last_run = {}

    def get_due_meters(self):
        """Gibt Liste der jetzt fälligen Zähler zurück."""
        now = time.monotonic()
        due = []
        for meter in self.meters:
            last = self._last_run.get(meter.name, 0)
            if now - last >= meter.interval_seconds:
                due.append(meter)
        return due

    def mark_done(self, meter_name):
        """Markiere Zähler als gerade abgefragt."""
        self._last_run[meter_name] = time.monotonic()

    def seconds_until_next(self):
        """Berechne Sekunden bis zum nächsten fälligen Zähler.

        Gibt 0 zurück wenn sofort ein Zähler fällig ist.
        """
        now = time.monotonic()
        min_wait = float("inf")
        for meter in self.meters:
            last = self._last_run.get(meter.name, 0)
            elapsed = now - last
            remaining = meter.interval_seconds - elapsed
            if remaining <= 0:
                return 0
            min_wait = min(min_wait, remaining)
        return min_wait if min_wait != float("inf") else 1.0
