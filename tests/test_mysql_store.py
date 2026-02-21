"""Tests für mbus.mysql_store — MySQL-Schreiber mit gemockter DB."""

from unittest.mock import patch, MagicMock, call

import pymysql
import pytest

from mbus.mysql_store import MySQLStore


def _wmz_data():
    return {
        "meter_id": 11367181,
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
        "access_number": 173,
        "volume_m3": 17957,
        "timestamp_meter": "2026-02-20 17:05:36",
    }


@pytest.fixture
def mock_conn():
    """Gemocktes pymysql.connect() und Cursor."""
    with patch("mbus.mysql_store.pymysql.connect") as mock_connect:
        conn = MagicMock()
        cursor = MagicMock()
        # SHOW TABLES gibt None zurück → Tabellen existieren schon
        cursor.fetchone.return_value = ("meter_data",)
        cursor.__enter__ = MagicMock(return_value=cursor)
        cursor.__exit__ = MagicMock(return_value=False)
        conn.cursor.return_value = cursor
        mock_connect.return_value = conn
        yield mock_connect, conn, cursor


class TestMySQLStoreInit:

    def test_connects_on_init(self, mock_conn):
        mock_connect, conn, cursor = mock_conn
        store = MySQLStore("host", "user", "pass", "db")
        mock_connect.assert_called_once()
        cfg = mock_connect.call_args[1]
        assert cfg["host"] == "host"
        assert cfg["user"] == "user"
        assert cfg["database"] == "db"

    def test_creates_tables_if_missing(self, mock_conn):
        mock_connect, conn, cursor = mock_conn
        # Tabellen existieren nicht
        cursor.fetchone.return_value = None
        store = MySQLStore("host", "user", "pass", "db")
        # Mindestens 2 CREATE TABLE Aufrufe
        create_calls = [c for c in cursor.execute.call_args_list
                        if "CREATE TABLE" in str(c)]
        assert len(create_calls) == 2

    def test_skips_create_if_tables_exist(self, mock_conn):
        mock_connect, conn, cursor = mock_conn
        cursor.fetchone.return_value = ("exists",)
        store = MySQLStore("host", "user", "pass", "db")
        create_calls = [c for c in cursor.execute.call_args_list
                        if "CREATE TABLE" in str(c)]
        assert len(create_calls) == 0


class TestMySQLStoreWrite:

    def test_store_meter_data(self, mock_conn):
        mock_connect, conn, cursor = mock_conn
        store = MySQLStore("h", "u", "p", "d")
        cursor.execute.reset_mock()

        store.store_meter_data(_wmz_data())
        # INSERT wurde aufgerufen
        insert_calls = [c for c in cursor.execute.call_args_list
                        if "INSERT INTO meter_data" in str(c)]
        assert len(insert_calls) == 1
        # Werte prüfen
        args = insert_calls[0][0]
        values = args[1]
        assert values[0] == 11367181  # meter_id
        assert values[1] == 4056      # energy_kwh
        assert values[2] == 373621    # volume_m3

    def test_store_warmwater_data(self, mock_conn):
        mock_connect, conn, cursor = mock_conn
        store = MySQLStore("h", "u", "p", "d")
        cursor.execute.reset_mock()

        store.store_warmwater_data(_acw_data())
        insert_calls = [c for c in cursor.execute.call_args_list
                        if "INSERT INTO warmwater_data" in str(c)]
        assert len(insert_calls) == 1
        args = insert_calls[0][0]
        values = args[1]
        assert values[0] == 25200151  # meter_id
        assert values[1] == 173       # access_number
        assert values[2] == 17957     # volume_m3

    def test_duplicate_insert_handled(self, mock_conn):
        mock_connect, conn, cursor = mock_conn
        store = MySQLStore("h", "u", "p", "d")
        cursor.execute.side_effect = pymysql.err.IntegrityError("Duplicate")
        # Darf keinen Fehler werfen
        store.store_meter_data(_wmz_data())

    def test_duplicate_warmwater_handled(self, mock_conn):
        mock_connect, conn, cursor = mock_conn
        store = MySQLStore("h", "u", "p", "d")
        cursor.execute.side_effect = pymysql.err.IntegrityError("Duplicate")
        store.store_warmwater_data(_acw_data())


class TestMySQLStoreReconnect:

    def test_reconnect_on_ping_failure(self, mock_conn):
        mock_connect, conn, cursor = mock_conn
        store = MySQLStore("h", "u", "p", "d")
        # Simuliere: ping schlägt fehl
        conn.ping.side_effect = Exception("Connection lost")
        cursor.execute.reset_mock()
        cursor.execute.side_effect = None
        cursor.fetchone.return_value = ("exists",)

        store.store_meter_data(_wmz_data())
        # connect wurde erneut aufgerufen (Reconnect)
        assert mock_connect.call_count == 2

    def test_close(self, mock_conn):
        mock_connect, conn, cursor = mock_conn
        store = MySQLStore("h", "u", "p", "d")
        store.close()
        conn.close.assert_called_once()

    def test_close_idempotent(self, mock_conn):
        mock_connect, conn, cursor = mock_conn
        store = MySQLStore("h", "u", "p", "d")
        store.close()
        store.close()  # Zweiter Aufruf darf nicht crashen
