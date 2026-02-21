"""Tests für mbus.meter_detect — Auto-Detection und Cache."""

import time
from unittest.mock import patch

from tests.conftest import MockFrame, MockRecord

from mbus.meter_detect import MeterTypeCache, detect_type

import pytest


# ======================== detect_type ========================

class TestDetectType:

    def test_detect_zri(self, zri_single_frame):
        assert detect_type(zri_single_frame) == "zri"

    def test_detect_itr(self, itr_frame):
        assert detect_type(itr_frame) == "itr"

    def test_detect_acw(self, acw_frame):
        assert detect_type(acw_frame) == "acw"

    def test_fallback_heat_medium(self):
        """Unbekannter Hersteller mit Medium 0x04 (Heat) → itr."""
        frame = MockFrame(meter_id=99999, manufacturer="XYZ", medium=0x04, records=[])
        assert detect_type(frame) == "itr"

    def test_fallback_warm_water_medium(self):
        """Unbekannter Hersteller mit Medium 0x06 (Warm Water) → acw."""
        frame = MockFrame(meter_id=99999, manufacturer="XYZ", medium=0x06, records=[])
        assert detect_type(frame) == "acw"

    def test_fallback_water_medium(self):
        """Unbekannter Hersteller mit Medium 0x07 (Water) → acw."""
        frame = MockFrame(meter_id=99999, manufacturer="XYZ", medium=0x07, records=[])
        assert detect_type(frame) == "acw"

    def test_unknown_raises(self):
        """Komplett unbekannter Hersteller + Medium → ValueError."""
        frame = MockFrame(meter_id=99999, manufacturer="XYZ", medium=0xFF, records=[])
        with pytest.raises(ValueError, match="Zählertyp nicht erkennbar"):
            detect_type(frame)

    def test_no_manufacturer_uses_medium(self):
        """Kein Hersteller-Attribut, aber bekanntes Medium → Fallback."""
        frame = MockFrame(meter_id=99999, medium=0x07, records=[])
        assert detect_type(frame) == "acw"


# ======================== MeterTypeCache ========================

class TestMeterTypeCache:

    def test_get_empty(self):
        cache = MeterTypeCache()
        assert cache.get("host", 8099, 4) is None

    def test_put_and_get(self):
        cache = MeterTypeCache()
        cache.put("host", 8099, 4, "zri")
        assert cache.get("host", 8099, 4) == "zri"

    def test_different_keys(self):
        cache = MeterTypeCache()
        cache.put("host1", 8099, 4, "zri")
        cache.put("host2", 8099, 4, "itr")
        assert cache.get("host1", 8099, 4) == "zri"
        assert cache.get("host2", 8099, 4) == "itr"

    def test_key_format(self):
        """Cache-Key ist host:port:address."""
        cache = MeterTypeCache()
        cache.put("myhost", 1234, 5, "acw")
        # Gleiche Kombination → hit
        assert cache.get("myhost", 1234, 5) == "acw"
        # Andere Adresse → miss
        assert cache.get("myhost", 1234, 6) is None

    def test_expiry(self):
        """Abgelaufener Eintrag wird nicht zurückgegeben."""
        cache = MeterTypeCache(ttl=0.1)
        cache.put("host", 8099, 4, "zri")
        assert cache.get("host", 8099, 4) == "zri"
        time.sleep(0.15)
        assert cache.get("host", 8099, 4) is None

    def test_overwrite(self):
        cache = MeterTypeCache()
        cache.put("host", 8099, 4, "zri")
        cache.put("host", 8099, 4, "itr")
        assert cache.get("host", 8099, 4) == "itr"
