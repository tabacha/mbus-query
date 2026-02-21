#!/bin/bash
API_SECRET="YOUR_API_SECRET_HERE"
TMP_FILE=$(mktemp mbus.XXXX )
LOG_FILE=/var/log/mbus-export.log
DAYS=60
echo export start $(date) >>$LOG_FILE

python3 /usr/local/bin/fetch_meter_data.py $DAYS > $TMP_FILE  2> $LOG_FILE
ls -la $TMP_FILE  >> $LOG_FILE
curl -X POST https://example.com/api/mbus/import/   -H "Authorization: Bearer ${API_SECRET}"   -H "Content-Type: application/json"   -d@${TMP_FILE}  >>$LOG_FILE 2>&1
echo export end $(date) >>$LOG_FILE
rm $TMP_FILE
