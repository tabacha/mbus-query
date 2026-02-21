"""Tests für mbus.parsers — ZRI, ITR, ACW Parsing."""

from mbus.parsers import parse_zri, parse_itr, parse_acw
from tests.conftest import MockFrame, MockRecord


# ======================== ZRI ========================

class TestParseZri:

    def test_energy_kwh(self, zri_single_frame, zri_multi_frame):
        data = parse_zri(zri_single_frame, zri_multi_frame)
        # 4056000 Wh → 4056 kWh
        assert data["energy_kwh"] == 4056

    def test_volume_m3(self, zri_single_frame, zri_multi_frame):
        data = parse_zri(zri_single_frame, zri_multi_frame)
        # 373.621 m³ → 373621 Milli-m³
        assert data["volume_m3"] == 373621

    def test_flow_temp(self, zri_single_frame, zri_multi_frame):
        data = parse_zri(zri_single_frame, zri_multi_frame)
        # 38.38 °C → 3838 (1e-2 °C)
        assert data["flow_temp"] == 3838

    def test_return_temp(self, zri_single_frame, zri_multi_frame):
        data = parse_zri(zri_single_frame, zri_multi_frame)
        assert data["return_temp"] == 3631

    def test_temp_diff(self, zri_single_frame, zri_multi_frame):
        data = parse_zri(zri_single_frame, zri_multi_frame)
        assert data["temp_diff"] == 207

    def test_power_100w(self, zri_single_frame, zri_multi_frame):
        data = parse_zri(zri_single_frame, zri_multi_frame)
        assert data["power_100w"] == 0

    def test_volume_flow(self, zri_single_frame, zri_multi_frame):
        data = parse_zri(zri_single_frame, zri_multi_frame)
        # 0.009 m³/h → 9 Milli-m³/h
        assert data["volume_flow"] == 9

    def test_operating_hours_from_seconds(self, zri_single_frame, zri_multi_frame):
        data = parse_zri(zri_single_frame, zri_multi_frame)
        # 40950000 Sekunden → 11375 Stunden
        assert data["operating_hours"] == 40950000 // 3600

    def test_error_flags(self, zri_single_frame, zri_multi_frame):
        data = parse_zri(zri_single_frame, zri_multi_frame)
        assert data["error_flags"] == 0

    def test_timestamp_meter(self, zri_single_frame, zri_multi_frame):
        data = parse_zri(zri_single_frame, zri_multi_frame)
        assert data["timestamp_meter"] == "2026-02-20 17:05:26"

    def test_timestamp_start_stop(self, zri_single_frame, zri_multi_frame):
        data = parse_zri(zri_single_frame, zri_multi_frame)
        assert data["timestamp_start"] == "2026-02-20 17:05:26"
        assert data["timestamp_stop"] == "2026-02-20 17:05:26"

    def test_meter_id(self, zri_single_frame, zri_multi_frame):
        data = parse_zri(zri_single_frame, zri_multi_frame)
        assert data["meter_id"] == 11367181

    def test_type_tag(self, zri_single_frame, zri_multi_frame):
        data = parse_zri(zri_single_frame, zri_multi_frame)
        assert data["type"] == "zri"

    def test_ignores_historical_records(self, zri_single_frame, zri_multi_frame):
        """Storage > 0 Records (historisch) dürfen nicht in die Daten einfließen."""
        data = parse_zri(zri_single_frame, zri_multi_frame)
        # Energy darf nicht den Wert aus storage=32 haben
        assert data["energy_kwh"] == 4056  # Nicht 3547

    def test_none_records_ignored(self, zri_single_frame, zri_multi_frame):
        """Records mit value=None dürfen keinen Fehler auslösen."""
        data = parse_zri(zri_single_frame, zri_multi_frame)
        assert "meter_id" in data

    def test_error_flags_ext_variant(self):
        """VIFUnitExt.ERROR_FLAGS wird korrekt erkannt."""
        frame = MockFrame(meter_id=99999, records=[
            MockRecord("VIFUnit.ENERGY_WH", "MeasureUnit.WH", 1000000),
            MockRecord("VIFUnit.VOLUME", "MeasureUnit.M3", 100.0),
            MockRecord("VIFUnit.FLOW_TEMPERATURE", "MeasureUnit.C", 50.0),
            MockRecord("VIFUnit.RETURN_TEMPERATURE", "MeasureUnit.C", 30.0),
            MockRecord("VIFUnit.TEMPERATURE_DIFFERENCE", "MeasureUnit.K", 20.0),
            MockRecord("VIFUnit.POWER_W", "MeasureUnit.W", 500),
            MockRecord("VIFUnit.VOLUME_FLOW", "MeasureUnit.M3_H", 1.0),
            MockRecord("VIFUnitExt.ERROR_FLAGS", "MeasureUnit.NONE", 42),
        ])
        data = parse_zri(frame, frame)
        assert data["error_flags"] == 42

    def test_power_kw(self):
        """Power in kW wird korrekt in 100W umgerechnet."""
        frame = MockFrame(meter_id=1, records=[
            MockRecord("VIFUnit.ENERGY_WH", "MeasureUnit.WH", 1000),
            MockRecord("VIFUnit.VOLUME", "MeasureUnit.M3", 1.0),
            MockRecord("VIFUnit.FLOW_TEMPERATURE", "MeasureUnit.C", 1.0),
            MockRecord("VIFUnit.RETURN_TEMPERATURE", "MeasureUnit.C", 1.0),
            MockRecord("VIFUnit.TEMPERATURE_DIFFERENCE", "MeasureUnit.K", 0.0),
            MockRecord("VIFUnit.POWER_KW", "MeasureUnit.KW", 12.5),
            MockRecord("VIFUnit.VOLUME_FLOW", "MeasureUnit.M3_H", 0.0),
        ])
        data = parse_zri(frame, frame)
        # 12.5 kW → 125 (100W-Einheiten)
        assert data["power_100w"] == 125


# ======================== ITR ========================

class TestParseItr:

    def test_energy_kwh(self, itr_frame):
        data = parse_itr(itr_frame)
        assert data["energy_kwh"] == 4896

    def test_volume_m3(self, itr_frame):
        data = parse_itr(itr_frame)
        # 571.27 m³ → 571270 Milli-m³
        assert data["volume_m3"] == 571270

    def test_flow_temp(self, itr_frame):
        data = parse_itr(itr_frame)
        # 56.7 °C → 5670 (1e-2 °C)
        assert data["flow_temp"] == 5670

    def test_return_temp(self, itr_frame):
        data = parse_itr(itr_frame)
        assert data["return_temp"] == 4910

    def test_temp_diff(self, itr_frame):
        data = parse_itr(itr_frame)
        assert data["temp_diff"] == 756

    def test_power_100w(self, itr_frame):
        data = parse_itr(itr_frame)
        # 4500 W → 45 (100W-Einheiten)
        assert data["power_100w"] == 45

    def test_volume_flow(self, itr_frame):
        data = parse_itr(itr_frame)
        assert data["volume_flow"] == 519

    def test_operating_hours_from_days(self, itr_frame):
        data = parse_itr(itr_frame)
        # 261 Tage → 6264 Stunden
        assert data["operating_hours"] == 261 * 24

    def test_timestamp_meter(self, itr_frame):
        data = parse_itr(itr_frame)
        assert data["timestamp_meter"] == "2026-02-20 17:05:37"

    def test_error_flags_always_zero(self, itr_frame):
        data = parse_itr(itr_frame)
        assert data["error_flags"] == 0

    def test_timestamp_start_equals_stop(self, itr_frame):
        data = parse_itr(itr_frame)
        assert data["timestamp_start"] == data["timestamp_stop"]

    def test_type_tag(self, itr_frame):
        data = parse_itr(itr_frame)
        assert data["type"] == "itr"

    def test_meter_id(self, itr_frame):
        data = parse_itr(itr_frame)
        assert data["meter_id"] == 25549995

    def test_operating_hours_seconds(self):
        """OPERATING_TIME in Sekunden wird korrekt umgerechnet."""
        frame = MockFrame(meter_id=1, records=[
            MockRecord("VIFUnit.ENERGY_WH", "MeasureUnit.WH", 0),
            MockRecord("VIFUnit.VOLUME", "MeasureUnit.M3", 0),
            MockRecord("VIFUnit.FLOW_TEMPERATURE", "MeasureUnit.C", 0),
            MockRecord("VIFUnit.RETURN_TEMPERATURE", "MeasureUnit.C", 0),
            MockRecord("VIFUnit.TEMPERATURE_DIFFERENCE", "MeasureUnit.K", 0),
            MockRecord("VIFUnit.POWER_W", "MeasureUnit.W", 0),
            MockRecord("VIFUnit.VOLUME_FLOW", "MeasureUnit.M3_H", 0),
            MockRecord("VIFUnit.OPERATING_TIME", "MeasureUnit.SECONDS", 7200),
        ])
        data = parse_itr(frame)
        assert data["operating_hours"] == 2


# ======================== ACW ========================

class TestParseAcw:

    def test_meter_id(self, acw_frame):
        data = parse_acw(acw_frame)
        assert data["meter_id"] == 25200151

    def test_access_number(self, acw_frame):
        data = parse_acw(acw_frame)
        assert data["access_number"] == 173

    def test_volume_m3(self, acw_frame):
        data = parse_acw(acw_frame)
        # 17.957 m³ → 17957 Milli-m³
        assert data["volume_m3"] == 17957

    def test_timestamp_meter(self, acw_frame):
        data = parse_acw(acw_frame)
        assert data["timestamp_meter"] == "2026-02-20 17:05:36"

    def test_type_tag(self, acw_frame):
        data = parse_acw(acw_frame)
        assert data["type"] == "acw"

    def test_ignores_storage_gt_zero(self, acw_frame):
        """Storage > 0 Records werden ignoriert."""
        data = parse_acw(acw_frame)
        # volume_m3 muss vom storage=0 Record sein, nicht 15000
        assert data["volume_m3"] == 17957

    def test_fallback_timestamp(self):
        """Ohne DateTime-Record wird aktuelle Zeit verwendet."""
        frame = MockFrame(meter_id=1, access_number=5, records=[
            MockRecord("VIFUnit.VOLUME", "MeasureUnit.M3", 10.0),
        ])
        data = parse_acw(frame)
        assert "timestamp_meter" in data
        # Muss ein plausibles Datumsformat sein
        assert len(data["timestamp_meter"]) >= 10
