# mbus-query

M-Bus (Meter-Bus) Zählerdaten-Erfassungsdienst. Liest Wärmemengenzähler und Warmwasserzähler per TCP/IP-Gateways aus und speichert die Daten in MySQL, InfluxDB, einer externen REST-API und optional per MQTT (mit Home Assistant Auto-Discovery).

## Features

- Automatische Erkennung des Zählertyps aus dem M-Bus Frame-Header
- Unterstützte Zählertypen: **ZRI** (Zenner), **ITR** (Allmess), **ACW** (Warmwasser)
- Parallele Abfrage mehrerer Gateways, sequenziell pro Bus
- Konfigurierbares Abfrageintervall pro Zähler
- Mehrere Speicher-Backends gleichzeitig nutzbar (jeweils per `enabled`-Flag)
- Graceful Shutdown via SIGTERM/SIGINT

## Voraussetzungen

- Python 3.10+
- M-Bus Zähler erreichbar über TCP/IP-Gateways (z.B. Relay/Konverter)
- Optional: MySQL/MariaDB, InfluxDB 1.x, MQTT-Broker

## Installation

```bash
git clone https://github.com/<user>/mbus-query.git
cd mbus-query
python3 -m venv venv
venv/bin/pip install -r requirements.txt
```

## Konfiguration

```bash
cp config.yaml.example config.yaml
```

Die `config.yaml` enthält alle Einstellungen: Datenbank-Zugänge, API-Credentials, MQTT-Broker und die Liste der Zähler. Jeder Exporter kann einzeln per `enabled: true/false` aktiviert werden.

Siehe `config.yaml.example` für eine vollständige Vorlage mit Dokumentation aller Felder.

## Nutzung

```bash
# Einmaliger Testlauf ohne Speicherung
venv/bin/python mbus_service.py --dry-run --once

# Dauerbetrieb
venv/bin/python mbus_service.py

# Eigene Config-Datei angeben
venv/bin/python mbus_service.py --config /pfad/zu/config.yaml
```

## systemd-Service

Eine Vorlage liegt in `mbus-query.service`. Pfade anpassen, dann:

```bash
sudo cp mbus-query.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now mbus-query
```

## Architektur

```
M-Bus Zähler (TCP/IP Gateways)
  → transport.py     — Socket-Kommunikation (SND_NKE, REQ_UD2, Multi-Telegramm)
  → meter_detect.py  — Auto-Detection des Zählertyps aus Frame-Header
  → parsers.py       — Zählertyp-spezifisches Parsing (ZRI, ITR, ACW)
  → scheduler.py     — Intervall-basierte Steuerung
  → mysql_store.py   — MySQL/MariaDB Speicherung
  → influx_store.py  — InfluxDB 1.x Speicherung
  → api_export.py    — REST-API Push (erster Tageswert)
  → mqtt_export.py   — MQTT mit Home Assistant Auto-Discovery
```

Zähler am selben Gateway werden sequenziell abgefragt (M-Bus ist ein Bus-System). Verschiedene Gateways werden parallel per `ThreadPoolExecutor` abgefragt.

## Tests

```bash
venv/bin/pip install pytest
pytest tests/
```

## Lizenz

MIT — siehe [LICENSE](LICENSE).
