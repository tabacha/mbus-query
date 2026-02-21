"""MySQL-Schreiber für M-Bus Zählerdaten.

Portiert die INSERT-Logik aus mbus-zri-lesen.py, mbus-itr-lesen.py,
mbus-acw-lesen.py. Nutzt PyMySQL statt mysqlclient.
"""

import logging

import pymysql

log = logging.getLogger(__name__)


class MySQLStore:
    """MySQL-Verbindung und Schreiber für Zählerdaten."""

    def __init__(self, host, user, password, database, port=3306):
        self._config = dict(
            host=host, user=user, password=password,
            database=database, port=port,
            autocommit=True,
            charset="utf8mb4",
        )
        self._conn = None
        self._ensure_connection()
        self._ensure_tables()

    def _ensure_connection(self):
        """Stelle DB-Verbindung her (mit Reconnect)."""
        if self._conn is not None:
            try:
                self._conn.ping(reconnect=True)
                return
            except Exception:
                self._conn = None
        self._conn = pymysql.connect(**self._config)
        log.info("MySQL verbunden: %s@%s/%s",
                 self._config["user"], self._config["host"],
                 self._config["database"])

    def _ensure_tables(self):
        """Erstelle Tabellen falls nicht vorhanden."""
        self._ensure_connection()
        with self._conn.cursor() as cur:
            cur.execute("SHOW TABLES LIKE 'meter_data'")
            if not cur.fetchone():
                cur.execute("""
                    CREATE TABLE meter_data (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        meter_id INT,
                        energy_kwh INT,
                        volume_m3 INT,
                        flow_temp INT,
                        return_temp INT,
                        temp_diff INT,
                        power_100w INT,
                        volume_flow INT,
                        timestamp_meter DATETIME,
                        operating_hours INT,
                        error_flags INT,
                        timestamp_start DATETIME,
                        timestamp_stop DATETIME,
                        UNIQUE INDEX (meter_id, timestamp_start)
                    )
                """)
                log.info("Tabelle meter_data erstellt")

            cur.execute("SHOW TABLES LIKE 'warmwater_data'")
            if not cur.fetchone():
                cur.execute("""
                    CREATE TABLE warmwater_data (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        meter_id BIGINT NOT NULL,
                        access_number INT,
                        volume_m3 INT,
                        timestamp_meter DATETIME,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        UNIQUE INDEX (meter_id, timestamp_meter)
                    )
                """)
                log.info("Tabelle warmwater_data erstellt")

    def store_meter_data(self, data):
        """Speichere WMZ-Daten (ZRI oder ITR) in meter_data."""
        self._ensure_connection()
        sql = """
            INSERT INTO meter_data (
                meter_id, energy_kwh, volume_m3, flow_temp, return_temp,
                temp_diff, power_100w, volume_flow, timestamp_meter,
                operating_hours, error_flags, timestamp_start, timestamp_stop
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """
        values = (
            int(data["meter_id"]),
            int(data["energy_kwh"]),
            int(data["volume_m3"]),
            int(data["flow_temp"]),
            int(data["return_temp"]),
            int(data["temp_diff"]),
            int(data["power_100w"]),
            int(data["volume_flow"]),
            data.get("timestamp_meter"),
            int(data["operating_hours"]),
            int(data.get("error_flags", 0)),
            data["timestamp_start"],
            data["timestamp_stop"],
        )
        try:
            with self._conn.cursor() as cur:
                cur.execute(sql, values)
            log.debug("MySQL meter_data: meter_id=%s gespeichert", data["meter_id"])
        except pymysql.err.IntegrityError:
            log.debug("MySQL meter_data: Duplikat für meter_id=%s ts=%s",
                      data["meter_id"], data["timestamp_start"])

    def store_warmwater_data(self, data):
        """Speichere Warmwasserzähler-Daten in warmwater_data."""
        self._ensure_connection()
        sql = """
            INSERT INTO warmwater_data (
                meter_id, access_number, volume_m3, timestamp_meter
            ) VALUES (%s, %s, %s, %s)
        """
        values = (
            int(data["meter_id"]),
            int(data.get("access_number", 0)),
            int(data["volume_m3"]),
            data["timestamp_meter"],
        )
        try:
            with self._conn.cursor() as cur:
                cur.execute(sql, values)
            log.debug("MySQL warmwater_data: meter_id=%s gespeichert", data["meter_id"])
        except pymysql.err.IntegrityError:
            log.debug("MySQL warmwater_data: Duplikat für meter_id=%s ts=%s",
                      data["meter_id"], data["timestamp_meter"])

    def close(self):
        if self._conn:
            self._conn.close()
            self._conn = None
