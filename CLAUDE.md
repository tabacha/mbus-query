# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Projekt

M-Bus (Meter-Bus) Zählerdaten-Erfassungsdienst für Wärmemengenzähler (WMZ) und Warmwasserzähler über mehrere Gebäude (Haus 5, Haus 7, Haus 11a). Läuft als systemd-Dauerdienst, liest Zähler per TCP, speichert in MySQL + InfluxDB 1.x, pusht den ersten Tageswert an eine externe API und publiziert optional per MQTT an Home Assistant.

## Befehle

```bash
# Tests ausführen
pytest tests/

# Einzelnen Test ausführen
pytest tests/test_parsers.py -k test_parse_zri

# Service manuell starten (dry-run, einmalig)
venv/bin/python mbus_service.py --dry-run --once

# Abhängigkeiten installieren
venv/bin/pip install -r requirements.txt
```

## Architektur

**Einstiegspunkt:** `mbus_service.py` — Hauptschleife mit Scheduler, graceful Shutdown via SIGTERM/SIGINT.

**Datenfluss:**
```
M-Bus Zähler (TCP/IP Gateways)
  → transport.py     — Socket-Kommunikation (SND_NKE, REQ_UD2, Multi-Telegramm mit FCB-Toggle)
  → meter_detect.py  — Auto-Detection des Zählertyps aus Frame-Header (Hersteller/Medium)
  → parsers.py       — Zählertyp-spezifisches Parsen der pyMeterBus TelegramLong-Objekte
  → scheduler.py     — Intervall-basierte Steuerung (monotonic time)
  → config.py        — YAML-Config-Laden, Exporter-Dataclasses (enabled/disabled)
  → mysql_store.py   — INSERT in meter_data / warmwater_data (Duplikat-Erkennung via UNIQUE INDEX)
  → influx_store.py  — Measurements: wmz, warmwater (mit haus/meter_id Tags)
  → api_export.py    — Erster Tageswert pro Zähler an externe API
  → mqtt_export.py   — MQTT-Publish mit Home Assistant Auto-Discovery (optional)
```

**Drei Zählertypen mit unterschiedlichem Parsing:**
- **ZRI** — Wärmemengenzähler, benötigt Single- UND Multi-Telegramm, nur storage_number==0 Records
- **ITR** — Wärmemengenzähler (Allmess), nur Single-Telegramm, andere Einheiten-Skalierung
- **ACW** — Warmwasserzähler, liefert nur Volumen + Zeitstempel

**Auto-Detection (`meter_detect.py`):**
Der Zählertyp wird automatisch aus dem M-Bus Frame-Header erkannt (Hersteller-Code → Parser-Typ, Fallback auf Medium-Feld). Ein 24h-RAM-Cache (`MeterTypeCache`) vermeidet wiederholte Detection. `type` in `config.yaml` ist optional als Override nutzbar.

**Einheiten-Konventionen (Legacy-Kompatibilität):**
Alle Werte werden als Integer gespeichert: volume_m3 = Milli-m³, flow_temp/return_temp = 1e-2 °C, power_100w = 100W-Einheiten, volume_flow = Milli-m³/h.

## Konfiguration

`config.yaml` im YAML-Format mit Sektionen: `mysql`, `influxdb`, `api`, `mqtt`, `meters`. Jeder Exporter hat ein `enabled`-Flag. Meter werden als Liste unter `meters` definiert mit: name, host, port, address, interval (z.B. `1min`, `2h`), haus, display_name. Optional: `type` (Override für Auto-Detection).

**Dependencies:** pyMeterBus, PyMySQL, influxdb, requests, PyYAML, paho-mqtt

## Deployment

systemd-Service `mbus-query.service` mit Python-venv. Zähler am gleichen Gateway werden sequenziell abgefragt (M-Bus ist ein Bus-System). Verschiedene Gateways werden parallel abgefragt (`ThreadPoolExecutor`), Storage danach sequenziell.
