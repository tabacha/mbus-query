"""Zähler-spezifisches Parsen der M-Bus Telegramme.

Portiert die Logik aus mbus-zri-lesen.py, mbus-itr-lesen.py, mbus-acw-lesen.py.
Die alten Skripte parseten XML-Output von mbus-tcp-request-data (libmbus).
Hier wird direkt das pyMeterBus TelegramLong-Objekt verarbeitet.
"""

import logging
from datetime import datetime

log = logging.getLogger(__name__)

# VIF-Type Strings von pyMeterBus für die Zuordnung zu unseren Feldern.
# pyMeterBus record.interpreted["type"] enthält z.B. "VIFUnit.ENERGY_WH"
# record.interpreted["unit"] enthält z.B. "MeasureUnit.WH"

# Mapping von VIF-Type auf unsere Feld-Namen
_ZRI_FIELD_MAP = {
    "VIFUnit.ENERGY_WH": "energy_wh",
    "VIFUnit.ENERGY_KWH": "energy_kwh",
    "VIFUnit.VOLUME": "volume_raw",
    "VIFUnit.FLOW_TEMPERATURE": "flow_temp_raw",
    "VIFUnit.RETURN_TEMPERATURE": "return_temp_raw",
    "VIFUnit.TEMPERATURE_DIFFERENCE": "temp_diff_raw",
    "VIFUnit.POWER_W": "power_raw",
    "VIFUnit.POWER_KW": "power_kw",
    "VIFUnit.VOLUME_FLOW": "volume_flow_raw",
    "VIFUnit.ON_TIME": "on_time_raw",
    "VIFUnit.FABRICATION_NO": "fabrication_no",
    "VIFUnit.ERROR_FLAGS": "error_flags",
    "VIFUnit.DATE_TIME": "datetime_raw",
}


def _get_meter_id(frame):
    """Extrahiere Meter-ID aus dem Frame Body Header (id_nr_field, BCD)."""
    return frame.body.bodyHeader.id_nr_field.decodeBCD


def _get_access_number(frame):
    """Extrahiere Access Number aus dem Frame Body Header."""
    return frame.body.bodyHeader.acc_nr_field.parts[0]


def _extract_records(frame):
    """Extrahiere alle DataRecords als Liste von interpreted-Dicts."""
    results = []
    for record in frame.records:
        try:
            rec = record.interpreted
            results.append(rec)
        except Exception as e:
            log.debug("Record konnte nicht interpretiert werden: %s", e)
    return results


def _find_record(records, vif_type, storage_number=0, function_type=None):
    """Finde einen Record nach VIF-Type und optionalem Storage Number."""
    for rec in records:
        if rec.get("type") == vif_type:
            if rec.get("storage_number", 0) == storage_number:
                if function_type is None or rec.get("function_type") == function_type:
                    return rec
    return None


def parse_zri(single_frame, multi_frame):
    """Parse WMZ ZRI Daten aus Single- und Multi-Telegramm.

    Die alten Skripte riefen erst mbus-tcp-request-data, dann
    mbus-tcp-request-data-multi-reply auf und sammelten alle
    DataRecords mit StorageNumber==0.

    Rückgabe: dict mit Feldern passend zur meter_data Tabelle.
    Werte in gleichen Einheiten wie die Alt-Skripte:
    - energy_kwh: kWh (Integer)
    - volume_m3: m³ * 1000 (Milli-m³, Integer) — wie "m m^3" im Original
    - flow_temp: °C * 100 (1e-2 °C, Integer)
    - return_temp: °C * 100 (1e-2 °C, Integer)
    - temp_diff: °C * 100 (1e-2 °C, Integer)
    - power_100w: Leistung in 100W Einheiten (Integer)
    - volume_flow: m³/h * 1000 (Milli-m³/h, Integer) — wie "m m^3/h" im Original
    - operating_hours: Stunden (Integer)
    - error_flags: Integer
    """
    meter_id = _get_meter_id(single_frame)

    # Records aus beiden Frames zusammenführen
    all_records = _extract_records(single_frame) + _extract_records(multi_frame)

    data = {"meter_id": meter_id, "type": "zri"}

    first_timestamp = None
    last_timestamp = None

    for rec in all_records:
        if rec.get("storage_number", 0) != 0:
            continue

        vif_type = rec.get("type", "")
        value = rec.get("value")

        if value is None:
            continue

        if "ENERGY" in vif_type:
            # Energy — bestimme Einheit aus dem Unit-String
            unit = rec.get("unit", "")
            if "KWH" in unit or "kWh" in unit.upper() if isinstance(unit, str) else False:
                data["energy_kwh"] = int(value)
            elif "WH" in unit:
                data["energy_kwh"] = int(value) // 1000
            else:
                data["energy_kwh"] = int(value)

        elif vif_type == "VIFUnit.VOLUME":
            # Volume — pyMeterBus liefert in m³ als Dezimalwert
            # Alt-Skript speicherte "m m^3" = Milli-m³
            data["volume_m3"] = int(round(float(value) * 1000))

        elif vif_type == "VIFUnit.FLOW_TEMPERATURE":
            # Temperatur in °C, wir speichern als 1e-2 °C
            data["flow_temp"] = int(round(float(value) * 100))

        elif vif_type == "VIFUnit.RETURN_TEMPERATURE":
            data["return_temp"] = int(round(float(value) * 100))

        elif vif_type == "VIFUnit.TEMPERATURE_DIFFERENCE":
            data["temp_diff"] = int(round(float(value) * 100))

        elif "POWER" in vif_type:
            # Power — pyMeterBus liefert in W oder kW
            unit = rec.get("unit", "")
            if "KW" in str(unit).upper():
                data["power_100w"] = int(round(float(value) * 10))
            else:
                data["power_100w"] = int(value) // 100

        elif vif_type == "VIFUnit.VOLUME_FLOW":
            # Volume Flow — in m³/h, wir speichern als Milli-m³/h
            data["volume_flow"] = int(round(float(value) * 1000))

        elif vif_type in ("VIFUnit.ON_TIME", "VIFUnit.OPERATING_TIME"):
            unit = str(rec.get("unit", "")).upper()
            val = int(value)
            if "SECOND" in unit:
                data["operating_hours"] = val // 3600
            elif "MINUTE" in unit:
                data["operating_hours"] = val // 60
            elif "DAY" in unit:
                data["operating_hours"] = val * 24
            else:
                data["operating_hours"] = val

        elif vif_type == "VIFUnit.FABRICATION_NO":
            pass

        elif vif_type in ("VIFUnit.ERROR_FLAGS", "VIFUnitExt.ERROR_FLAGS"):
            data["error_flags"] = int(value)

        elif vif_type in ("VIFUnit.DATE_TIME", "VIFUnit.DATE_TIME_GENERAL"):
            ts = str(value)
            if first_timestamp is None:
                first_timestamp = ts
            last_timestamp = ts
            data["timestamp_meter"] = ts

    data.setdefault("error_flags", 0)
    data.setdefault("operating_hours", 0)

    # Timestamps für die DB
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    data["timestamp_start"] = first_timestamp or now
    data["timestamp_stop"] = last_timestamp or now

    # Timestamps bereinigen (Z entfernen wie im Alt-Skript)
    for key in ("timestamp_start", "timestamp_stop", "timestamp_meter"):
        if key in data and isinstance(data[key], str):
            data[key] = data[key].replace("Z", "").replace("T", " ")

    return data


def parse_itr(frame):
    """Parse WMZ ITR/Allmess Daten aus einem einzelnen Telegramm.

    Gleiche Felder wie ZRI, aber andere Einheiten-Skalierung:
    - Volume kommt als 1e-2 m³ → speichern als Milli-m³ (* 10)
    - Flow/Return Temp als 1e-1 °C → speichern als 1e-2 °C (* 10)
    - Operating Time in Tagen → * 24 für Stunden
    - Error Flags immer 0
    """
    meter_id = _get_meter_id(frame)
    records = _extract_records(frame)

    data = {"meter_id": meter_id, "type": "itr"}

    timestamp = None

    for rec in records:
        vif_type = rec.get("type", "")
        value = rec.get("value")

        if value is None:
            continue

        if "ENERGY" in vif_type:
            unit = rec.get("unit", "")
            if "KWH" in str(unit).upper():
                data["energy_kwh"] = int(value)
            elif "WH" in str(unit).upper():
                data["energy_kwh"] = int(value) // 1000
            else:
                data["energy_kwh"] = int(value)

        elif vif_type == "VIFUnit.VOLUME":
            # pyMeterBus liefert in m³, wir speichern als Milli-m³
            data["volume_m3"] = int(round(float(value) * 1000))

        elif vif_type == "VIFUnit.FLOW_TEMPERATURE":
            data["flow_temp"] = int(round(float(value) * 100))

        elif vif_type == "VIFUnit.RETURN_TEMPERATURE":
            data["return_temp"] = int(round(float(value) * 100))

        elif vif_type == "VIFUnit.TEMPERATURE_DIFFERENCE":
            data["temp_diff"] = int(round(float(value) * 100))

        elif "POWER" in vif_type:
            unit = rec.get("unit", "")
            if "KW" in str(unit).upper():
                data["power_100w"] = int(round(float(value) * 10))
            else:
                data["power_100w"] = int(value) // 100

        elif vif_type == "VIFUnit.VOLUME_FLOW":
            data["volume_flow"] = int(round(float(value) * 1000))

        elif vif_type in ("VIFUnit.ON_TIME", "VIFUnit.OPERATING_TIME"):
            unit = str(rec.get("unit", "")).upper()
            val = int(value)
            if "SECOND" in unit:
                data["operating_hours"] = val // 3600
            elif "MINUTE" in unit:
                data["operating_hours"] = val // 60
            elif "DAY" in unit:
                data["operating_hours"] = val * 24
            else:
                data["operating_hours"] = val

        elif vif_type in ("VIFUnit.DATE_TIME", "VIFUnit.DATE_TIME_GENERAL"):
            timestamp = str(value)
            data["timestamp_meter"] = timestamp

    data["error_flags"] = 0
    data.setdefault("operating_hours", 0)

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    ts = timestamp or now
    if isinstance(ts, str):
        ts = ts.replace("Z", "").replace("T", " ")
    data["timestamp_start"] = ts
    data["timestamp_stop"] = ts

    if "timestamp_meter" in data and isinstance(data["timestamp_meter"], str):
        data["timestamp_meter"] = data["timestamp_meter"].replace("Z", "").replace("T", " ")

    return data


def parse_acw(frame):
    """Parse Warmwasserzähler (ACW/Allmess) Daten.

    Rückgabe: dict mit meter_id, access_number, volume_m3, timestamp_meter.
    volume_m3 in Milli-m³ (Integer) wie "m m^3" im Original.
    """
    meter_id = _get_meter_id(frame)
    access_number = _get_access_number(frame)
    records = _extract_records(frame)

    data = {
        "meter_id": meter_id,
        "access_number": access_number,
        "type": "acw",
    }

    for rec in records:
        if rec.get("storage_number", 0) != 0:
            continue

        vif_type = rec.get("type", "")
        value = rec.get("value")

        if vif_type == "VIFUnit.VOLUME" and value is not None:
            # pyMeterBus liefert m³, Alt-Skript speicherte "m m^3" (Milli-m³)
            data["volume_m3"] = int(round(float(value) * 1000))

        elif vif_type in ("VIFUnit.DATE_TIME", "VIFUnit.DATE_TIME_GENERAL") and value is not None:
            ts = str(value).replace("Z", "").replace("T", " ")
            data["timestamp_meter"] = ts

    if "timestamp_meter" not in data:
        data["timestamp_meter"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    return data
