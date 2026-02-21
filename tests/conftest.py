"""Gemeinsame Test-Fixtures: Mock-Frames die echte pyMeterBus-Objekte nachbilden."""

import pytest


class MockField:
    """Simuliert ein pyMeterBus TelegramField."""

    def __init__(self, bcd=None, parts=None):
        self._bcd = bcd
        self.parts = parts or []

    @property
    def decodeBCD(self):
        return self._bcd


class MockMediumField:
    """Simuliert das measure_medium_field im Body Header."""

    def __init__(self, medium=0x04):
        self.parts = [medium]


class MockBodyHeader:
    def __init__(self, meter_id, access_number=0, medium=0x04):
        self.id_nr_field = MockField(bcd=meter_id)
        self.acc_nr_field = MockField(parts=[access_number])
        self.measure_medium_field = MockMediumField(medium)


class MockRecord:
    """Simuliert ein pyMeterBus TelegramVariableDataRecord."""

    def __init__(self, vif_type, unit, value, storage_number=0):
        self._data = {
            "type": vif_type,
            "unit": unit,
            "value": value,
            "storage_number": storage_number,
        }

    @property
    def interpreted(self):
        return dict(self._data)


class MockBody:
    def __init__(self, header):
        self.bodyHeader = header


class MockFrame:
    """Simuliert ein pyMeterBus TelegramLong mit Records."""

    def __init__(self, meter_id, records, access_number=0,
                 manufacturer=None, medium=0x04):
        self.body = MockBody(MockBodyHeader(meter_id, access_number, medium))
        self.records = records
        self.manufacturer = manufacturer


# ---------- ZRI-Fixture (echte Werte vom Dry-Run) ----------

@pytest.fixture
def zri_single_frame():
    """Simuliert Single-Frame eines ZRI-Zählers (Haus5, Addr 4)."""
    return MockFrame(meter_id=11367181, manufacturer="ZRI", medium=0x04, records=[
        MockRecord("VIFUnit.FABRICATION_NO", "MeasureUnit.NONE", 11367181),
        MockRecord("VIFUnit.ENERGY_WH", "MeasureUnit.WH", 4056000),
        MockRecord("VIFUnit.DATE", "MeasureUnit.DATE", "2026-01-01", storage_number=8),
        MockRecord("VIFUnit.ENERGY_WH", "MeasureUnit.WH", 2785000, storage_number=8),
        MockRecord("VIFUnit.VOLUME", "MeasureUnit.M3", 373.621),
        MockRecord("VIFUnit.FLOW_TEMPERATURE", "MeasureUnit.C", 38.38),
        MockRecord("VIFUnit.RETURN_TEMPERATURE", "MeasureUnit.C", 36.31),
        MockRecord("VIFUnit.TEMPERATURE_DIFFERENCE", "MeasureUnit.K", 2.07),
        MockRecord("VIFUnit.POWER_W", "MeasureUnit.W", 0),
        MockRecord("VIFUnit.VOLUME_FLOW", "MeasureUnit.M3_H", 0.009),
        MockRecord("VIFUnit.DATE_TIME_GENERAL", "MeasureUnit.DATE_TIME", "2026-02-20T17:05:26"),
        MockRecord("VIFUnit.OPERATING_TIME", "MeasureUnit.SECONDS", 40950000),
        MockRecord("VIFUnitExt.ERROR_FLAGS", "MeasureUnit.NONE", 0),
        MockRecord(None, None, None),  # Record 17 ist None
    ])


@pytest.fixture
def zri_multi_frame():
    """Simuliert Multi-Frame eines ZRI-Zählers (gleiche Daten + historische)."""
    return MockFrame(meter_id=11367181, manufacturer="ZRI", medium=0x04, records=[
        MockRecord("VIFUnit.FABRICATION_NO", "MeasureUnit.NONE", 11367181),
        MockRecord("VIFUnit.ENERGY_WH", "MeasureUnit.WH", 4056000),
        MockRecord("VIFUnit.VOLUME", "MeasureUnit.M3", 373.621),
        MockRecord("VIFUnit.FLOW_TEMPERATURE", "MeasureUnit.C", 38.38),
        MockRecord("VIFUnit.RETURN_TEMPERATURE", "MeasureUnit.C", 36.31),
        MockRecord("VIFUnit.TEMPERATURE_DIFFERENCE", "MeasureUnit.K", 2.07),
        MockRecord("VIFUnit.POWER_W", "MeasureUnit.W", 0),
        MockRecord("VIFUnit.VOLUME_FLOW", "MeasureUnit.M3_H", 0.009),
        MockRecord("VIFUnit.DATE_TIME_GENERAL", "MeasureUnit.DATE_TIME", "2026-02-20T17:05:26"),
        MockRecord("VIFUnit.OPERATING_TIME", "MeasureUnit.SECONDS", 40950000),
        MockRecord("VIFUnitExt.ERROR_FLAGS", "MeasureUnit.NONE", 0),
        # Historische Records (storage > 0) — sollten ignoriert werden
        MockRecord("VIFUnit.DATE", "MeasureUnit.DATE", "2026-02-01", storage_number=32),
        MockRecord("VIFUnit.ENERGY_WH", "MeasureUnit.WH", 3547000, storage_number=32),
        MockRecord("VIFUnit.VOLUME", "MeasureUnit.M3", 327.607, storage_number=32),
    ])


# ---------- ITR-Fixture ----------

@pytest.fixture
def itr_frame():
    """Simuliert Frame eines ITR/Allmess-Zählers (Haus7, Addr 80)."""
    return MockFrame(meter_id=25549995, manufacturer="ITR", medium=0x04, records=[
        MockRecord("VIFUnit.ENERGY_WH", "MeasureUnit.WH", 4896000),
        MockRecord("VIFUnit.VOLUME", "MeasureUnit.M3", 571.27),
        MockRecord("VIFUnit.POWER_W", "MeasureUnit.W", 4500),
        MockRecord("VIFUnit.VOLUME_FLOW", "MeasureUnit.M3_H", 0.519),
        MockRecord("VIFUnit.FLOW_TEMPERATURE", "MeasureUnit.C", 56.7),
        MockRecord("VIFUnit.RETURN_TEMPERATURE", "MeasureUnit.C", 49.1),
        MockRecord("VIFUnit.TEMPERATURE_DIFFERENCE", "MeasureUnit.K", 7.56),
        MockRecord("VIFUnit.OPERATING_TIME", "MeasureUnit.DAYS", 261),
        MockRecord("VIFUnit.DATE_TIME_GENERAL", "MeasureUnit.DATE_TIME", "2026-02-20T17:05:37"),
    ])


# ---------- ACW-Fixture ----------

@pytest.fixture
def acw_frame():
    """Simuliert Frame eines ACW Warmwasserzählers (Haus5, Addr 150)."""
    return MockFrame(meter_id=25200151, access_number=173, manufacturer="ACW", medium=0x07, records=[
        MockRecord("VIFUnit.VOLUME", "MeasureUnit.M3", 17.957),
        MockRecord("VIFUnit.DATE_TIME_GENERAL", "MeasureUnit.DATE_TIME", "2026-02-20T17:05:36"),
        # Storage > 0 Record — sollte ignoriert werden
        MockRecord("VIFUnit.VOLUME", "MeasureUnit.M3", 15.0, storage_number=1),
    ])
