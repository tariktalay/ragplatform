#!/bin/sh
# Ajan çalışırken sohbet servisini (api) yeniden başlatır. Kapalı ağ kurulumunu kullanır, gerçek model çağırmaz.
#   sh evaluation/restart.sh        kaldırmak için: sh evaluation/airgap.sh down
set -eu
cd "$(dirname "$0")/.."
export FAKE_SECONDS=4  # koşu, yeniden başlatmaya yetecek kadar sürsün
dc() { WEB_PORT=8081 docker compose -p belge-kapali -f compose.yaml -f compose.airgap.yaml "$@"; }
dc up -d --wait 2>&1 | tail -1
dc run --rm -T evaluation python -m evaluation.restart | while read -r line; do
  echo "$line"
  [ "$line" = HAZIR ] && { dc restart api 2>&1 | tail -1; }
done
