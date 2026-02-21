#!/usr/bin/env python3
"""M-Bus Auslese-Dauerdienst.

Liest konfigurierte M-Bus Zähler in definierten Intervallen aus,
speichert in MySQL + InfluxDB, pusht den ersten Tageswert an die API
und publiziert optional per MQTT an Home Assistant.

Wird als systemd-Dienst betrieben (mbus-query.service).
"""

import argparse
import json
import logging
import signal
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from mbus.transport import mbus_request, mbus_request_multi
from mbus.parsers import parse_zri, parse_itr, parse_acw
from mbus.scheduler import Scheduler, load_meters
from mbus.meter_detect import MeterTypeCache, detect_type
from mbus.config import load_config, get_mysql_config, get_influx_config, get_api_config, get_mqtt_config
from mbus.mysql_store import MySQLStore
from mbus.influx_store import InfluxStore
from mbus.api_export import ApiExporter
from mbus.mqtt_export import MqttExporter

CONFIG_PATH = "config.yaml"

cli = argparse.ArgumentParser(description="M-Bus Auslese-Dauerdienst")
cli.add_argument("--dry-run", action="store_true",
                 help="Nur M-Bus lesen, nichts speichern/senden")
cli.add_argument("--once", action="store_true",
                 help="Alle Zähler einmal lesen und beenden")
cli.add_argument("--config", default=CONFIG_PATH,
                 help="Pfad zur config.yaml")

# Logging nach stdout (systemd journal)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    stream=sys.stdout,
)
log = logging.getLogger("mbus_service")

# Graceful Shutdown
_running = True


def _shutdown(signum, frame):
    global _running
    log.info("Signal %d empfangen, fahre herunter...", signum)
    _running = False


signal.signal(signal.SIGTERM, _shutdown)
signal.signal(signal.SIGINT, _shutdown)

# Auto-Detection Cache (24h TTL)
_type_cache = MeterTypeCache()


def read_meter(meter):
    """Lese einen Zähler aus und gib die geparsten Daten zurück.

    Typ-Bestimmung: Config-Override > Cache > Auto-Detection aus Frame.
    """
    # 1. Typ bestimmen: Config-Override oder Cache
    meter_type = meter.meter_type or _type_cache.get(
        meter.host, meter.port, meter.address
    )

    # 2. Immer Single-Request ausführen (wird für alle Typen gebraucht)
    frame = mbus_request(meter.host, meter.port, meter.address)

    # 3. Falls Typ noch unbekannt → aus Frame erkennen und cachen
    if meter_type is None:
        meter_type = detect_type(frame)
        _type_cache.put(meter.host, meter.port, meter.address, meter_type)
        log.info("Auto-Detection: %s → %s", meter.name, meter_type)

    # 4. Typ-spezifisches Parsing
    if meter_type == "zri":
        # ZRI braucht zusätzlich Multi-Request
        multi = mbus_request_multi(meter.host, meter.port, meter.address)
        return parse_zri(frame, multi)
    elif meter_type == "itr":
        return parse_itr(frame)
    elif meter_type == "acw":
        return parse_acw(frame)
    else:
        raise ValueError(f"Unbekannter Zählertyp: {meter_type}")


def _read_gateway(gateway, meters):
    """Lese alle Zähler eines Gateways sequenziell (M-Bus = Bus).

    Gibt Liste von (meter, data) Tupeln zurück.
    Fehlgeschlagene Zähler werden geloggt und übersprungen.
    """
    results = []
    for meter in meters:
        if not _running:
            break
        try:
            log.info("Lese %s (%s) @ %s addr=%d",
                     meter.name, meter.meter_type or "auto",
                     gateway, meter.address)
            data = read_meter(meter)
            results.append((meter, data))
            log.info("OK: %s meter_id=%s", meter.name, data.get("meter_id"))
        except Exception as e:
            log.error("Fehler beim Lesen von %s: %s", meter.name, e)
    return results


def main():
    global _running

    args = cli.parse_args()
    dry_run = args.dry_run
    once = args.once

    if dry_run:
        log.info("=== DRY-RUN Modus — keine Daten werden gespeichert/gesendet ===")

    log.info("M-Bus Service startet...")

    # Config laden
    config = load_config(args.config)

    # Zähler laden
    meters = load_meters(config)
    if not meters:
        log.error("Keine Zähler konfiguriert!")
        sys.exit(1)

    log.info("%d Zähler konfiguriert", len(meters))

    # Stores initialisieren (nur wenn nicht dry-run, und nur wenn enabled)
    mysql = None
    influx = None
    api = None
    mqtt_exp = None

    if not dry_run:
        mysql_cfg = get_mysql_config(config)
        if mysql_cfg.enabled:
            mysql = MySQLStore(
                host=mysql_cfg.host,
                user=mysql_cfg.user,
                password=mysql_cfg.password,
                database=mysql_cfg.database,
                port=mysql_cfg.port,
            )

        influx_cfg = get_influx_config(config)
        if influx_cfg.enabled:
            influx = InfluxStore(
                host=influx_cfg.host,
                port=influx_cfg.port,
                database=influx_cfg.database,
            )

        api_cfg = get_api_config(config)
        if api_cfg.enabled:
            api = ApiExporter(
                url=api_cfg.url,
                secret=api_cfg.secret,
            )

        mqtt_cfg = get_mqtt_config(config)
        if mqtt_cfg.enabled:
            mqtt_exp = MqttExporter(
                broker=mqtt_cfg.broker,
                port=mqtt_cfg.port,
                username=mqtt_cfg.username,
                password=mqtt_cfg.password,
                topic_prefix=mqtt_cfg.topic_prefix,
                ha_discovery=mqtt_cfg.ha_discovery,
                ha_discovery_prefix=mqtt_cfg.ha_discovery_prefix,
            )

    # Scheduler
    scheduler = Scheduler(meters)

    log.info("Service bereit, starte Hauptschleife")

    while _running:
        due = scheduler.get_due_meters()

        # Gruppiere nach Gateway (host:port) für sequenzielle Abfrage
        gateways = {}
        for meter in due:
            key = f"{meter.host}:{meter.port}"
            gateways.setdefault(key, []).append(meter)

        # Gateways parallel abfragen (innerhalb eines Gateways sequenziell)
        all_results = []
        if gateways:
            with ThreadPoolExecutor(max_workers=len(gateways)) as pool:
                futures = {
                    pool.submit(_read_gateway, gw, ms): gw
                    for gw, ms in gateways.items()
                }
                for future in as_completed(futures):
                    gw = futures[future]
                    try:
                        all_results.extend(future.result())
                    except Exception as e:
                        log.error("Gateway %s Fehler: %s", gw, e)

        # Storage sequenziell (MySQL/InfluxDB-Clients nicht thread-safe)
        for meter, data in all_results:
            data_type = data.get("type")
            haus = meter.haus

            if dry_run:
                log.info("DRY-RUN Daten: %s", json.dumps(data, default=str, indent=2))
            else:
                if mysql:
                    try:
                        if data_type in ("zri", "itr"):
                            mysql.store_meter_data(data)
                        elif data_type == "acw":
                            mysql.store_warmwater_data(data)
                    except Exception as e:
                        log.error("MySQL Fehler für %s: %s", meter.name, e)

                if influx:
                    try:
                        if data_type in ("zri", "itr"):
                            influx.store_meter_data(data, haus=haus)
                        elif data_type == "acw":
                            influx.store_warmwater_data(data, haus=haus)
                    except Exception as e:
                        log.error("InfluxDB Fehler für %s: %s", meter.name, e)

                if api:
                    try:
                        api.push_if_first_today(data)
                    except Exception as e:
                        log.error("API-Push Fehler für %s: %s", meter.name, e)

                if mqtt_exp:
                    try:
                        if data_type in ("zri", "itr"):
                            mqtt_exp.store_meter_data(
                                data, meter_name=meter.name,
                                display_name=meter.display_name, haus=haus)
                        elif data_type == "acw":
                            mqtt_exp.store_warmwater_data(
                                data, meter_name=meter.name,
                                display_name=meter.display_name, haus=haus)
                    except Exception as e:
                        log.error("MQTT Fehler für %s: %s", meter.name, e)

            scheduler.mark_done(meter.name)

        # --once: nach einem Durchlauf beenden
        if once:
            break

        # Warte bis nächster Zähler fällig
        if _running:
            wait = scheduler.seconds_until_next()
            wait = min(wait, 10.0)  # Max 10s warten (für Shutdown-Reaktion)
            if wait > 0:
                time.sleep(wait)

    # Aufräumen
    log.info("Fahre herunter...")
    if mysql:
        mysql.close()
    if influx:
        influx.close()
    if mqtt_exp:
        mqtt_exp.close()
    log.info("Service beendet")


if __name__ == "__main__":
    main()
