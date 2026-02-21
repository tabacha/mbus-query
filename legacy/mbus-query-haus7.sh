#!/bin/bash

LOCK_FILE="/run/mbus-wmz-read-7.lock"
TIMESTAMP_FILE="/run/mbus-wmz-read-7.last"

# Debug/Verbose nur wenn gesetzt (z.B. MBUS_VERBOSE=1)
: "${MBUS_VERBOSE:=}"

exec 200>"$LOCK_FILE" || exit 1
flock -n 200 || {
  echo "Script läuft bereits – Abbruch."
  exit 0
}

log() { [ -n "$MBUS_VERBOSE" ] && date "+%H:%M:%S" && printf '%s\n' "$*"; }

run() {
  # Ausgabe nur im Verbose-Fall: der echte Befehl, der gleich läuft
  log "+ $*"
  "$@"
  # absichtlich KEIN "set -e": die Python-Skripte liefern Codes teils falsch zurück
}

# WMZ Haus7 (Allmess)
log "Allmess"
run /usr/local/bin/mbus-itr-lesen.py mbushaus7.netz.anders-hamburg.de 8099 80
run /usr/local/bin/mbus-itr-lesen.py mbushaus7.netz.anders-hamburg.de 8099 81
run /usr/local/bin/mbus-itr-lesen.py mbushaus7.netz.anders-hamburg.de 8099 82

#log "WMZ Haus5"
#run /usr/local/bin/mbus-zri-lesen.py mbushaus5.netz.anders-hamburg.de 8099 4
#run /usr/local/bin/mbus-zri-lesen.py mbushaus5.netz.anders-hamburg.de 8099 5
#run /usr/local/bin/mbus-zri-lesen.py mbushaus5.netz.anders-hamburg.de 8099 6

# Wenn das Timestamp-File existiert und jünger als 119 Minuten ist → abbrechen
if [ -f "$TIMESTAMP_FILE" ] && ! find "$TIMESTAMP_FILE" -mmin +119 >/dev/null; then
  exit 0
fi

#log "WarmWasser Allmess Haus5 25200151"
#run /usr/local/bin/mbus-acw-lesen.py mbushaus5.netz.anders-hamburg.de 8099 150
#log "WarmWasser Allmess Haus5 25200163"
#run /usr/local/bin/mbus-acw-lesen.py mbushaus5.netz.anders-hamburg.de 8099 151

log "WarmWasser Allmess Haus7 25200177"
run /usr/local/bin/mbus-acw-lesen.py mbushaus7.netz.anders-hamburg.de 8099 70
log "WarmWasser Allmess Haus7 25200173"
run /usr/local/bin/mbus-acw-lesen.py mbushaus7.netz.anders-hamburg.de 8099 71
log "WarmWasser Allmess Haus7 25200153"
run /usr/local/bin/mbus-acw-lesen.py mbushaus7.netz.anders-hamburg.de 8099 72

#log "WarmWasser Haus11a"
#run /usr/local/bin/mbus-acw-lesen.py freenas.netz.anders-hamburg.de 10001 11
# WarmWasser (Allmess) Haus11a
# TODO
# /usr/local/bin/mbus-acw-lesen.sh mbushaus11a.netz.anders-hamburg.de 8099 11



# Timestamp aktualisieren
touch "$TIMESTAMP_FILE"
