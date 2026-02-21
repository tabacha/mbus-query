"""Auto-Detection des Zählertyps aus M-Bus Frame-Headern.

M-Bus Frames enthalten im Header den Hersteller (3-Buchstaben-Code) und das
Medium (Wärme/Warmwasser). Da Zähler nur alle ~4 Jahre getauscht werden,
reicht ein 24h-RAM-Cache.
"""

import logging
import time

log = logging.getLogger(__name__)

# Hersteller-Code → Parser-Typ
_MANUFACTURER_MAP = {
    "ZRI": "zri",
    "ITR": "itr",
    "ACW": "acw",
}

# Medium-Feld → Parser-Typ (Fallback wenn Hersteller unbekannt)
# 0x04 = Heat (Wärme), 0x06 = Warm Water, 0x07 = Water
_MEDIUM_MAP = {
    0x04: "itr",   # generischer Wärmezähler
    0x06: "acw",   # Warmwasser
    0x07: "acw",   # Wasser
}

_DEFAULT_TTL = 24 * 3600  # 24 Stunden


class MeterTypeCache:
    """TTL-basierter RAM-Cache für erkannte Zählertypen."""

    def __init__(self, ttl=_DEFAULT_TTL):
        self._cache = {}  # key → (meter_type, expiry_monotonic)
        self._ttl = ttl

    def get(self, host, port, address):
        """Liefert gecachten Typ oder None."""
        key = f"{host}:{port}:{address}"
        entry = self._cache.get(key)
        if entry is None:
            return None
        meter_type, expiry = entry
        if time.monotonic() > expiry:
            del self._cache[key]
            return None
        return meter_type

    def put(self, host, port, address, meter_type):
        """Speichere erkannten Typ im Cache."""
        key = f"{host}:{port}:{address}"
        self._cache[key] = (meter_type, time.monotonic() + self._ttl)


def detect_type(frame):
    """Erkenne Zählertyp aus M-Bus Frame-Header.

    Prüft zuerst frame.manufacturer gegen bekannte Hersteller-Codes,
    dann als Fallback das Medium-Feld.

    Raises:
        ValueError: Wenn weder Hersteller noch Medium bekannt sind.
    """
    # Hersteller-Code prüfen
    manufacturer = getattr(frame, "manufacturer", None)
    if manufacturer and manufacturer in _MANUFACTURER_MAP:
        meter_type = _MANUFACTURER_MAP[manufacturer]
        log.debug("Typ %s erkannt via Hersteller %s", meter_type, manufacturer)
        return meter_type

    # Fallback: Medium-Feld
    try:
        medium = frame.body.bodyHeader.measure_medium_field.parts[0]
    except (AttributeError, IndexError):
        medium = None

    if medium is not None and medium in _MEDIUM_MAP:
        meter_type = _MEDIUM_MAP[medium]
        log.debug("Typ %s erkannt via Medium 0x%02x", meter_type, medium)
        return meter_type

    raise ValueError(
        f"Zählertyp nicht erkennbar: manufacturer={manufacturer!r}, medium={medium!r}"
    )
