#!/usr/bin/env bash
set -euo pipefail

USER=${USER:-pi}
HOST=${HOST:-192.168.101.230}
DEST=${DEST:-/home/pi/smart_alarm_project}

TARGET="$USER@$HOST"

ssh "$TARGET" "mkdir -p $DEST/photos"
scp sensor_real.py app_mqtt.py setup.sh "$TARGET:$DEST/"
if [ -d photos ]; then
  scp -r photos "$TARGET:$DEST/"
fi

ssh "$TARGET" "cd $DEST && bash setup.sh"
echo "Deploy selesai ke $TARGET:$DEST"
