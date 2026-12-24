#!/bin/sh
# Kurar ve başlatır. Yeniden çalıştırmak güvenlidir: dolu ayarlara ve var olan kullanıcılara dokunmaz.
#   ./baslat.sh                internetli kurulum, görüntüleri derler
#   ./baslat.sh --internetsiz  taşınmış görüntü ve modellerle kurar, hiçbir şey indirmez
set -eu
umask 077
cd "$(dirname "$0")"

case "${1:-}" in
  ""|--internetsiz) ;;
  *) echo "Bilinmeyen seçenek: $1"; exit 1 ;;
esac

command -v docker >/dev/null || { echo "Docker kurulu değil."; exit 1; }
docker info >/dev/null 2>&1 || { echo "Docker çalışmıyor. Önce Docker'ı aç."; exit 1; }

if [ ! -f .env ]; then
  cp .env.example .env
  chmod 600 .env
  case "$(uname -m)" in
    arm64|aarch64) sed 's/^TEI_TAG=.*/TEI_TAG=cpu-arm64-1.10/' .env > .env.yeni && cat .env.yeni > .env && rm .env.yeni ;;
  esac
  echo ".env oluşturuldu."
fi

# Boş veritabanı parolaları rastgele dolar.
for name in POSTGRES_PASSWORD APP_DB_PASSWORD RUNNER_DB_PASSWORD WORKER_DB_PASSWORD; do
  if grep -q "^$name=\$" .env; then
    value=$(LC_ALL=C tr -dc 'A-Za-z0-9' < /dev/urandom | head -c 32)
    sed "s/^$name=\$/$name=$value/" .env > .env.yeni && cat .env.yeni > .env && rm .env.yeni
  fi
done

if grep -q '^LLM_API_KEY=$' .env && grep -q '^LLM_BASE_URL=https://' .env; then
  echo "Dil modeli anahtarı boş. .env dosyasında LLM_API_KEY satırını doldurup bu betiği yeniden çalıştır."
  echo "Kurum içi model anahtar istemiyorsa LLM_API_KEY=yok yaz."
  exit 1
fi

if [ "${1:-}" = "--internetsiz" ]; then
  missing=""
  for image in $(docker compose config --images | sort -u); do
    docker image inspect "$image" >/dev/null 2>&1 || missing="$missing $image"
  done
  for file in embed/tokenizer.json rerank/tokenizer.json docling; do
    [ -e "models/$file" ] || missing="$missing models/$file"
  done
  if [ -n "$missing" ]; then
    echo "İnternetsiz kurulum için eksik olanlar:$missing"
    echo "Hazırlama adımları docs/kurulum.md dosyasında."
    exit 1
  fi
  docker compose up -d --wait --no-build --pull never
else
  echo "Kuruluyor. İlk seferde görüntüler ve modeller indiği için uzun sürer."
  docker compose build
  docker compose up -d --wait
fi

users=$(docker compose exec -T postgres psql -U postgres -d belge -tAc "SELECT count(*) FROM users")
if [ "$users" = "0" ]; then
  echo
  echo "Örnek kullanıcılar. Parolalar yalnızca şimdi görünür:"
  docker compose run --rm -T migrate python -m app.users 2>/dev/null
fi

port=$(sed -n 's/^WEB_PORT=//p' .env)
echo
echo "Hazır: http://localhost:${port:-8080}"
