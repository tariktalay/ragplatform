#!/bin/sh
# Kapalı ağ denemesi: ayrı bir kurulum açar, her servisten dışarı çıkmayı dener, sonra belge yükleyip soru sorar.
# Ana kurulumla aynı anda çalışacak bellek yoksa önce ana kurulumu durdur: docker compose stop
#   sh evaluation/airgap.sh [stress.py seçenekleri]      kaldırmak için: sh evaluation/airgap.sh down
set -eu
cd "$(dirname "$0")/.."
# .env'de dış arama modeli olsa da deneme yerel servislerle koşar.
dc() { EMBED_BASE_URL= RERANK_BASE_URL= RERANK_FORMAT= EMBED_COPIES=1 RERANK_COPIES=1 WEB_PORT=8081 docker compose -p belge-kapali -f compose.yaml -f compose.airgap.yaml "$@"; }

if [ "${1:-}" = down ]; then dc --profile tools down -v; exit; fi
dc up -d --wait 2>&1 | tail -1

echo "Dışarı çıkış denemeleri (hepsi başarısız olmalı):"
PY='import socket,sys
for host, port in (("1.1.1.1", 443), ("example.com", 443)):
    try:
        socket.create_connection((host, port), 4); print("  AÇIK", sys.argv[1], host); sys.exit()
    except OSError: pass
print("  kapalı", sys.argv[1])'
for s in api runner worker llm-gateway fake-llm; do dc exec -T "$s" python -c "$PY" "$s"; done
for s in postgres embed rerank; do
  dc exec -T "$s" bash -c "(timeout 4 bash -c 'exec 3<>/dev/tcp/1.1.1.1/443' || timeout 4 bash -c 'exec 3<>/dev/tcp/example.com/443') 2>/dev/null && echo '  AÇIK $s' || echo '  kapalı $s'"
done
dc exec -T web sh -c "(wget -q -T 4 -O /dev/null https://1.1.1.1 || wget -q -T 4 -O /dev/null https://example.com) 2>/dev/null && echo '  AÇIK web' || echo '  kapalı web'"

echo "Belge yükleme ve soru:"
dc run --rm -T evaluation python -m evaluation.stress "$@"
