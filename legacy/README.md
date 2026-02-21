# Legacy-Skripte (veraltet)

Diese Dateien sind die ursprüngliche Implementierung des M-Bus-Auslesesystems.
Sie werden **nicht mehr aktiv genutzt** und dienen nur als Referenz.

Abgelöst durch den neuen reinen Python-Dienst `mbus_service.py` (siehe Hauptverzeichnis).

## Dateien

### Shell-Skripte (Cron-gesteuert)

| Datei | Beschreibung |
|-------|-------------|
| `mbus-query-haus5.sh` | Cron-Job: Alle ZRI- und ACW-Zähler an Haus 5 sequenziell abfragen |
| `mbus-query-haus7.sh` | Cron-Job: Alle ITR- und ACW-Zähler an Haus 7 sequenziell abfragen |
| `mbus-query.sh` | Kombiniert: Beide Häuser + Haus 11a in einem Skript |
| `mbus-meter-export.sh` | Täglicher Export der letzten 60 Tage an die Nebenkosten-API |
| `mbus-acw-lesen.sh` | (Leer, wurde durch .py ersetzt) |
| `mbus-itr-lesen.sh` | (Leer, wurde durch .py ersetzt) |

### Python-Skripte (von Shell-Skripten aufgerufen)

| Datei | Beschreibung |
|-------|-------------|
| `mbus-zri-lesen.py` | WMZ ZRI auslesen: Ruft `mbus-tcp-request-data` + `mbus-tcp-request-data-multi-reply` (libmbus C-Binary) auf, parst XML, schreibt in MySQL `meter_data` |
| `mbus-itr-lesen.py` | WMZ ITR/Allmess auslesen: Ruft `mbus-tcp-request-data` auf, parst XML mit abweichender Einheiten-Skalierung (1e-1°C, Tage statt Stunden) |
| `mbus-acw-lesen.py` | Warmwasserzähler auslesen: Ruft `mbus-tcp-request-data` auf, schreibt in MySQL `warmwater_data` |

## Abhängigkeiten (nicht mehr benötigt)

- `mbus-tcp-request-data` — C-Binary aus libmbus, gibt XML auf stdout aus
- `mbus-tcp-request-data-multi-reply` — C-Binary für Multi-Telegramm-Abruf
- `/etc/mbus_db_config.ini` — MySQL-Zugangsdaten (jetzt in `config.ini`)
- Crontab-Einträge (jetzt ersetzt durch `mbus-query.service`)

## Datenbank-Schema (unverändert)

Die neuen Module verwenden exakt die gleichen Tabellen und Feldnamen:

- `meter_data` — WMZ-Daten (ZRI + ITR)
- `warmwater_data` — Warmwasserzähler-Daten (ACW)
