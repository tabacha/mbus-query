#!/usr/bin/python3

import xml.etree.ElementTree as ET
import MySQLdb
import configparser
import subprocess
import argparse

parser = argparse.ArgumentParser(description='M-Bus TCP Request Tool')
parser.add_argument('mbus_ip', type=str, help='Die IP-Adresse des M-Bus Geräts (z.B. 192.168.1.39)')
parser.add_argument('mbus_port', type=int, help='Der Port des M-Bus Geräts (z.B. 8099)')
parser.add_argument('mbus_addr', type=int, help='Die Adresse des M-Bus Geräts (z.B. 1)')
args = parser.parse_args()

mbus_ip = args.mbus_ip
mbus_port = str(args.mbus_port)
mbus_addr = str(args.mbus_addr)  # wird nicht verwendet, aber bleibt erhalten

# Kommandos ausführen
try:
    output = subprocess.check_output(["mbus-tcp-request-data", mbus_ip, mbus_port, mbus_addr], text=True)
    root = ET.fromstring(output)
except Exception:
    exit(1)

value_to_sql = {
    "Fabrication number": "meter_id",
    "Energy (kWh)": "energy_kwh",
    "Volume (1e-2  m^3)": "volume_m3",
    "Flow temperature (1e-1 deg C)": "flow_temp_-1deg",
    "Return temperature (1e-1 deg C)": "return_temp_-1deg",
    "Temperature Difference (1e-2  deg C)": "temp_diff_-2deg",
    "Power (100 W)": "power_100w",
    "Volume flow (m m^3/h)": "volume_flow",
    "Time Point (time & date)": "timetamp_meter",
    "Operating time (days)": "operating_days"
}

data = {}

# <SlaveInformation> auslesen
slave_info = root.find("SlaveInformation")
if slave_info is not None:
    data["meter_id"] = int(slave_info.findtext("Id"))

# Daten aus <DataRecord> sammeln
for record in root.findall('DataRecord'):
    unit = record.findtext('Unit')
    value = record.findtext('Value')
    timestamp = record.findtext('Timestamp')

    if unit in value_to_sql and value is not None:
        key = value_to_sql[unit]
        data[key] = value
        data['timestamp'] = timestamp.replace("Z", "")

# Pflichtfelder prüfen
required_keys = [
    "meter_id", "energy_kwh", "volume_m3", "flow_temp_-1deg", "return_temp_-1deg",
    "temp_diff_-2deg", "power_100w", "volume_flow", "timetamp_meter",
    "operating_days", "timestamp"
]
if not all(k in data for k in required_keys):
    exit(1)

# Umrechnen
try:
    volume_m3 = int(data["volume_m3"])  # schon als 1e-2 m^3 → direkt speichern
    flow_temp = round(int(data["flow_temp_-1deg"]) * 10)  # 1e-1°C → 1e-2°C
    return_temp = round(int(data["return_temp_-1deg"]) * 10)
    operating_hours = int(data["operating_days"]) * 24
except Exception:
    exit(1)

# DB verbinden
config = configparser.ConfigParser()
config.read("/etc/mbus_db_config.ini")
db = MySQLdb.connect(
    host=config["mysql"]["host"],
    user=config["mysql"]["user"],
    password=config["mysql"]["password"],
    database=config["mysql"]["database"]
)
cursor = db.cursor()

# Tabelle anlegen falls nötig
cursor.execute("SHOW TABLES LIKE 'meter_data'")
if not cursor.fetchone():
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
        UNIQUE INDEX (meter_id, timestamp_start)
    )
    """)

# INSERT
sql = """
INSERT INTO meter_data (
    meter_id, energy_kwh, volume_m3, flow_temp, return_temp,
    temp_diff, power_100w, volume_flow, timestamp_meter, operating_hours,
    error_flags, timestamp_start, timestamp_stop
) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
"""

values = (
    int(data["meter_id"]),
    int(data["energy_kwh"]),
    volume_m3,
    flow_temp,
    return_temp,
    int(data["temp_diff_-2deg"]),
    int(data["power_100w"]),
    int(data["volume_flow"]),
    data["timetamp_meter"],
    operating_hours,
    0,
    data["timestamp"],  # start
    data["timestamp"],  # stop (identisch)
)

cursor.execute(sql, values)
db.commit()
cursor.close()
db.close()
