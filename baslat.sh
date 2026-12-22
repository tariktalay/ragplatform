#!/bin/sh
# Kurar ve başlatır. Yeniden çalıştırmak güvenlidir: dolu ayarlara ve var olan kullanıcılara dokunmaz.
set -eu
umask 077
cd "$(dirname "$0")"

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

echo "Kuruluyor. İlk seferde görüntüler ve modeller indiği için uzun sürer."
docker compose build
docker compose up -d --wait

users=$(docker compose exec -T postgres psql -U postgres -d belge -tAc "SELECT count(*) FROM users")
if [ "$users" = "0" ]; then
  echo
  echo "Örnek kullanıcılar. Parolalar yalnızca şimdi görünür:"
  docker compose run --rm -T migrate python -m app.users 2>/dev/null
fi

port=$(sed -n 's/^WEB_PORT=//p' .env)
echo
echo "Hazır: http://localhost:${port:-8080}"
