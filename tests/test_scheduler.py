"""Tests für mbus.scheduler — Intervall-Parsing und Scheduling."""

import time

from mbus.scheduler import Scheduler, MeterConfig, parse_interval, load_meters


# ======================== parse_interval ========================

class TestParseInterval:

    def test_minutes(self):
        assert parse_interval("1min") == 60

    def test_minutes_multi(self):
        assert parse_interval("5min") == 300

    def test_hours(self):
        assert parse_interval("2h") == 7200

    def test_seconds(self):
        assert parse_interval("30s") == 30

    def test_bare_number(self):
        assert parse_interval("120") == 120

    def test_whitespace(self):
        assert parse_interval("  1min  ") == 60

    def test_uppercase_ignored(self):
        # Input wird lowercased
        assert parse_interval("1MIN") == 60


# ======================== load_meters ========================

class TestLoadMeters:

    def test_loads_meter(self):
        config = {"meters": [{
            "name": "test_zri_1", "type": "zri",
            "host": "localhost", "port": 8099,
            "address": 4, "interval": "1min",
            "haus": "haus5",
        }]}
        meters = load_meters(config)
        assert len(meters) == 1
        m = meters[0]
        assert m.name == "test_zri_1"
        assert m.meter_type == "zri"
        assert m.host == "localhost"
        assert m.port == 8099
        assert m.address == 4
        assert m.interval_seconds == 60
        assert m.haus == "haus5"

    def test_no_meters_section(self):
        config = {"mysql": {"host": "localhost"}}
        meters = load_meters(config)
        assert len(meters) == 0

    def test_loads_meter_without_type(self):
        """Zähler ohne type → meter_type is None (Auto-Detection)."""
        config = {"meters": [{
            "name": "test_auto_1",
            "host": "localhost", "port": 8099,
            "address": 4, "interval": "1min",
        }]}
        meters = load_meters(config)
        assert len(meters) == 1
        assert meters[0].meter_type is None

    def test_skips_invalid_entry(self):
        config = {"meters": [{"name": "broken", "type": "zri", "host": "localhost"}]}
        # Fehlende port/address/interval → wird übersprungen
        meters = load_meters(config)
        assert len(meters) == 0

    def test_multiple_meters(self):
        config = {"meters": [
            {"name": "a", "type": "zri", "host": "h1", "port": 1, "address": 1, "interval": "1min"},
            {"name": "b", "type": "itr", "host": "h2", "port": 2, "address": 2, "interval": "2h"},
            {"name": "c", "type": "acw", "host": "h3", "port": 3, "address": 3, "interval": "30s"},
        ]}
        meters = load_meters(config)
        assert len(meters) == 3
        types = {m.meter_type for m in meters}
        assert types == {"zri", "itr", "acw"}

    def test_display_name(self):
        config = {"meters": [{
            "name": "test_1", "host": "h", "port": 1, "address": 1,
            "interval": "1min", "display_name": "Wohnung West",
        }]}
        meters = load_meters(config)
        assert meters[0].display_name == "Wohnung West"

    def test_display_name_fallback_to_name(self):
        """Ohne display_name wird name als Fallback verwendet."""
        config = {"meters": [{
            "name": "test_1", "host": "h", "port": 1, "address": 1,
            "interval": "1min",
        }]}
        meters = load_meters(config)
        assert meters[0].display_name == "test_1"

    def test_haus_default_empty(self):
        config = {"meters": [{
            "name": "x", "host": "h", "port": 1, "address": 1, "interval": "1min",
        }]}
        meters = load_meters(config)
        assert meters[0].haus == ""


# ======================== Scheduler ========================

class TestScheduler:

    def _make_meter(self, name="test", interval=60):
        return MeterConfig(
            name=name, host="localhost", port=8099,
            address=1, interval_seconds=interval, meter_type="zri",
        )

    def test_all_due_initially(self):
        """Beim Start sind alle Zähler sofort fällig."""
        meters = [self._make_meter("a"), self._make_meter("b")]
        sched = Scheduler(meters)
        due = sched.get_due_meters()
        assert len(due) == 2

    def test_not_due_after_mark_done(self):
        meter = self._make_meter("a", interval=60)
        sched = Scheduler([meter])
        sched.mark_done("a")
        due = sched.get_due_meters()
        assert len(due) == 0

    def test_due_again_after_interval(self):
        meter = self._make_meter("a", interval=0)  # 0s Intervall
        sched = Scheduler([meter])
        sched.mark_done("a")
        # Bei 0s Intervall sofort wieder fällig
        due = sched.get_due_meters()
        assert len(due) == 1

    def test_seconds_until_next_zero_when_due(self):
        meter = self._make_meter("a", interval=60)
        sched = Scheduler([meter])
        assert sched.seconds_until_next() == 0

    def test_seconds_until_next_positive_after_done(self):
        meter = self._make_meter("a", interval=60)
        sched = Scheduler([meter])
        sched.mark_done("a")
        wait = sched.seconds_until_next()
        assert 0 < wait <= 60

    def test_seconds_until_next_no_meters(self):
        sched = Scheduler([])
        assert sched.seconds_until_next() == 1.0

    def test_mixed_intervals(self):
        """Zähler mit kurzem Intervall wird zuerst wieder fällig."""
        fast = self._make_meter("fast", interval=1)
        slow = self._make_meter("slow", interval=3600)
        sched = Scheduler([fast, slow])
        sched.mark_done("fast")
        sched.mark_done("slow")
        time.sleep(1.1)
        due = sched.get_due_meters()
        names = [m.name for m in due]
        assert "fast" in names
        assert "slow" not in names
