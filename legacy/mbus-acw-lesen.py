#!/usr/bin/python3

import xml.etree.ElementTree as ET
import MySQLdb
import configparser
import subprocess
import argparse

# Argumente definieren
parser = argparse.ArgumentParser(description='M-Bus Warmwasserzähler auslesen')
parser.add_argument('mbus_ip', type=str, help='Die IP-Adresse des M-Bus Geräts (z.B. 192.168.1.39)')
parser.add_argument('mbus_port', type=int, help='Der Port des M-Bus Geräts (z.B. 8099)')
parser.add_argument('mbus_addr', type=int, help='Die Adresse des M-Bus Geräts (z.B. 1)')
args = parser.parse_args()

mbus_ip = args.mbus_ip
mbus_port = str(args.mbus_port)
mbus_addr = str(args.mbus_addr)

# XML vom Gerät abrufen
try:
    output = subprocess.check_output(
        ["mbus-tcp-request-data", mbus_ip, mbus_port, mbus_addr],
        text=True
    )
    root = ET.fromstring(output)
except Exception:
    exit(1)

# Relevante Felder extrahieren
meter_id = None
access_number = None
volume_m3 = None
timestamp = None

slave_info = root.find("SlaveInformation")
if slave_info is not None:
    meter_id = int(slave_info.findtext("Id"))
    access_number = int(slave_info.findtext("AccessNumber"))

for record in root.findall("DataRecord"):
    if record.findtext("StorageNumber") == "0" and record.findtext("Unit") == "Volume (m m^3)":
        volume_m3 = int(record.findtext("Value"))
        timestamp = record.findtext("Timestamp").replace("Z", "")
        break

if None in (meter_id, access_number, volume_m3, timestamp):
    exit(1)

# DB-Verbindung vorbereiten
config = configparser.ConfigParser()
config.read("/etc/mbus_db_config.ini")

db = MySQLdb.connect(
    host=config["mysql"]["host"],
    user=config["mysql"]["user"],
    password=config["mysql"]["password"],
    database=config["mysql"]["database"]
)
cursor = db.cursor()

# Tabelle anlegen, falls sie nicht existiert
cursor.execute("SHOW TABLES LIKE 'warmwater_data'")
if not cursor.fetchone():
    cursor.execute("""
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

# Einfügen oder updaten
sql = """
INSERT INTO warmwater_data (
    meter_id, access_number, volume_m3, timestamp_meter
) VALUES (%s, %s, %s, %s)
"""

cursor.execute(sql, (meter_id, access_number, volume_m3, timestamp))
db.commit()

cursor.close()
db.close()
