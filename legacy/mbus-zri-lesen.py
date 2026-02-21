#!/usr/bin/python3

import xml.etree.ElementTree as ET
import MySQLdb
import configparser
import subprocess
import argparse
parser = argparse.ArgumentParser(description='M-Bus TCP Request Tool')

    
value_to_sql={
    "Fabrication number": "meter_id",
    "Energy (kWh)": "energy_kwh",
    "Volume (m m^3)": "volume_m3",
    "Flow temperature (1e-2 deg C)": "flow_temp_-2deg",
    "Return temperature (1e-2 deg C)": "return_temp_-2deg",
    "Temperature Difference (1e-2  deg C)": "temp_diff_-2deg",
    "Power (100 W)":"power_100w",
    "Volume flow (m m^3/h)": "volume_flow",
    "Time Point (time & date)":"timetamp_meter",
    "Operating time (hours)":"operating_hours",
    "Error flags":"error_flags",
    }

data = {}
first_timestamp=None
last_timestamp=None

def cmd_xml_parse(command):
    global data,first_timestamp,last_timestamp
    try:
        # Befehl ausführen und Ausgabe lesen
        output = subprocess.check_output(command, text=True)
    except subprocess.CalledProcessError as e:
        print(f"Fehler beim Ausführen des Befehls: {e}")
        exit(1)


    # XML aus der Ausgabe parsen
    try:
        root = ET.fromstring(output)
    except ET.ParseError as e:
        print(f"Fehler beim Parsen der XML: {e}")
        exit(1)
    


    # Durch die DataRecord-Elemente iterieren
    for record in root.findall('DataRecord'):
        storage_number_element = record.find('StorageNumber')  
        # Überprüfen, ob das Element existiert und nicht None ist
        if storage_number_element is not None and storage_number_element.text == '0':
            # Auf andere Elemente ebenfalls prüfen, bevor deren Textwert extrahiert wird
            function = record.find('Function').text if record.find('Function') is not None else 'N/A'
            unit = record.find('Unit').text if record.find('Unit') is not None else 'N/A'
            value = record.find('Value').text if record.find('Value') is not None else 'N/A'
            timestamp = record.find('Timestamp').text if record.find('Timestamp') is not None else 'N/A'

            # Gefilterten DataRecord speichern
            data[value_to_sql[unit]]=value
            if first_timestamp is None:
                first_timestamp=timestamp
            last_timestamp=timestamp



# Argumente definieren
parser.add_argument('mbus_ip', type=str, help='Die IP-Adresse des M-Bus Geräts (z.B. 192.168.1.39)')
parser.add_argument('mbus_port', type=int, help='Der Port des M-Bus Geräts (z.B. 8099)')
parser.add_argument('mbus_addr', type=int, help='Die Adresse des M-Bus Geräts (z.B. 1)')

# Argumente parsen
args = parser.parse_args()

mbus_ip=args.mbus_ip
mbus_port=f"{args.mbus_port}"
mbus_addr=f"{args.mbus_addr}"

config = configparser.ConfigParser()
config.read("/etc/mbus_db_config.ini")

# Verbindung zu MySQL-Datenbank herstellen mit den Daten aus der Konfigurationsdatei
db = MySQLdb.connect(
    host=config["mysql"]["host"],
    user=config["mysql"]["user"],
    password=config["mysql"]["password"],
    database=config["mysql"]["database"]
)

# Standardoutput des Befehls abrufen
# Aus irgendeinen Grund muss man das erstmal machen.
for command in  [ ["mbus-tcp-request-data", mbus_ip, mbus_port, mbus_addr], ["mbus-tcp-request-data-multi-reply",  mbus_ip, mbus_port, mbus_addr]]:
    cmd_xml_parse(command)
    
data['timestamp_start']=first_timestamp.replace("Z", "")
data['timestamp_stop']=last_timestamp.replace("Z", "")


# Cursor zum Ausführen von SQL-Befehlen
cursor = db.cursor()

# Überprüfen, ob die Tabelle bereits existiert
cursor.execute("SHOW TABLES LIKE 'meter_data'")
if not cursor.fetchone():
    # Tabelle erstellen (falls noch nicht vorhanden) mit Indizes
    cursor.execute("""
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
        UNIQUE INDEX (meter_id, timestamp_start)  -- Eindeutiger Index
    )
    """)


# Die Daten in die Tabelle einfügen
sql = """
INSERT INTO meter_data (
    meter_id, energy_kwh, volume_m3, flow_temp, return_temp,
    temp_diff, power_100w, volume_flow, timestamp_meter, operating_hours,
    error_flags, timestamp_start, timestamp_stop
) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
"""

# Werte aus dem Dictionary in die SQL-Anweisung einsetzen
values = (
    int(data["meter_id"]),
    int(data["energy_kwh"]),
    int(data["volume_m3"]),
    int(data["flow_temp_-2deg"]),
    int(data["return_temp_-2deg"]),
    int(data["temp_diff_-2deg"]),
    int(data["power_100w"]),
    int(data["volume_flow"]),
    data["timetamp_meter"],
    int(data["operating_hours"]),
    int(data["error_flags"]),
    data["timestamp_start"],
    data["timestamp_stop"]
)

# SQL-Befehl ausführen und Daten einfügen
cursor.execute(sql, values)

# Änderungen an der Datenbank speichern
db.commit()

# Verbindung schließen
cursor.close()
db.close()


