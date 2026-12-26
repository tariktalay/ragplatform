#!/bin/sh
# Kurar ve başlatır. Yeniden çalıştırmak güvenlidir: dolu ayarlara ve var olan kullanıcılara dokunmaz.
#   ./baslat.sh                internetli kurulum; hazır pakette görüntüleri indirir, depoda derler
#   ./baslat.sh --internetsiz  taşınmış görüntü ve modellerle kurar, hiçbir şey indirmez
set -eu
umask 077
cd "$(dirname "$0")"

# .env'deki bir ayarı okur, yazar. Değer awk'a ortamdan gider: içindeki özel karakterler bozulmaz, komut satırında görünmez.
setting() { sed -n "s/^$1=//p" .env | tail -n 1; }
save() {
  NAME="$1" VALUE="$2" awk 'index($0, ENVIRON["NAME"] "=") == 1 { if (!done) print ENVIRON["NAME"] "=" ENVIRON["VALUE"]; done = 1; next } { print }
    END { if (!done) print ENVIRON["NAME"] "=" ENVIRON["VALUE"] }' .env > .env.yeni && cat .env.yeni > .env && rm .env.yeni
}

case "${1:-}" in
  ""|--internetsiz) ;;
  *) echo "Bilinmeyen seçenek: $1"; exit 1 ;;
esac

command -v docker >/dev/null || { echo "Docker kurulu değil. Kurulum: https://docs.docker.com/get-started/get-docker/"; exit 1; }
docker compose version >/dev/null 2>&1 || { echo "Docker Compose v2 bulunamadı. Docker'ı güncelle."; exit 1; }

# macOS'ta Docker Desktop'ın penceresi açık kalıp motoru kapanmış olabilir. Uygulamayı yeniden açmak ikisinde de motoru başlatır;
# "docker desktop start" o durumda "zaten çalışıyor" deyip bir şey yapmaz.
if ! docker info >/dev/null 2>&1 && [ "$(uname)" = Darwin ] && open -a Docker 2>/dev/null; then
  echo "Docker'ın motoru kapalı, başlatılıyor (en çok 2 dakika)."
  tries=0
  until docker info >/dev/null 2>&1 || [ "$tries" -ge 60 ]; do sleep 2; tries=$((tries + 1)); done
fi
if ! reason=$(docker info 2>&1 >/dev/null); then
  echo "Docker'a bağlanılamadı. Docker'ın yanıtı:"
  echo "$reason"
  case "$reason" in
    *"permission denied"*) echo "Kullanıcının Docker yetkisi yok: https://docs.docker.com/engine/install/linux-postinstall/" ;;
    *) if [ "$(uname)" = Linux ]; then echo "Docker servisini başlat (sudo systemctl start docker; WSL'de Docker Desktop'ı aç) ve bu betiği yeniden çalıştır."
       else echo "Docker penceresi açık olsa bile motoru kapalı olabilir. Docker'dan tümüyle çık, yeniden aç ve bu betiği yeniden çalıştır."; fi ;;
  esac
  exit 1
fi

if [ ! -f .env ]; then
  # Yeni parolalar eski veritabanını açmaz; kurulum ortada takılmasın diye baştan söylenir.
  volume="${COMPOSE_PROJECT_NAME:-belge-analiz}_veritabani"
  if docker volume inspect "$volume" >/dev/null 2>&1; then
    echo "Bu bilgisayarda önceki kurulumun veritabanı duruyor ($volume), ama bu klasörde onun parolalarını tutan .env yok."
    echo "Eski veriler gerekiyorsa önceki klasördeki .env dosyasını buraya kopyala."
    echo "Gerekmiyorsa ayrı bir adla kur: COMPOSE_PROJECT_NAME=belge-yeni ./baslat.sh"
    echo "(Sonraki docker compose komutlarının başına da aynı COMPOSE_PROJECT_NAME yazılır.)"
    exit 1
  fi
  cp .env.example .env
  chmod 600 .env
  case "$(docker info --format '{{.Architecture}}')" in
    arm64|aarch64) save TEI_TAG cpu-arm64-1.10 ;;
  esac
  echo ".env oluşturuldu."
fi

# Boş veritabanı parolaları rastgele dolar.
for name in POSTGRES_PASSWORD APP_DB_PASSWORD RUNNER_DB_PASSWORD WORKER_DB_PASSWORD; do
  if grep -q "^$name=\$" .env; then
    save "$name" "$(LC_ALL=C tr -dc 'A-Za-z0-9' < /dev/urandom | head -c 32)"
  fi
done

# Anahtar indirmeden önce, ücretsiz bir istekle (/models) denetlenir. Yalnızca 401 "anahtar yanlış" sayılır;
# başka yanıtlar sağlayıcıya göre değişir ve kurulumu durdurmaz.
key_status() {
  command -v curl >/dev/null || { echo 000; return; }
  printf 'Authorization: Bearer %s' "$(setting LLM_API_KEY)" |
    curl -s -m 20 -o /dev/null -w '%{http_code}' -H @- "$(setting LLM_BASE_URL)/models" || true
}
ask_key() {
  echo "Dil modeli: $(setting LLM_BASE_URL)"
  printf "API anahtarını yapıştır (ekranda görünmez; .env'e kendin yazacaksan boş bırak): "
  trap 'stty echo; exit 1' INT TERM
  stty -echo; read -r key || key=""; stty echo
  trap - INT TERM
  echo
  key=$(printf %s "$key" | LC_ALL=C tr -cd '!-~')  # kopyalarken karışan boşluk ve görünmez karakterler atılır
  [ -z "$key" ] || save LLM_API_KEY "$key"
}

case "$(setting LLM_BASE_URL)" in https://*)
  if [ -z "$(setting LLM_API_KEY)" ] && [ -t 0 ]; then ask_key; fi
  if [ -z "$(setting LLM_API_KEY)" ]; then
    echo "Dil modeli anahtarı boş. .env dosyasında LLM_API_KEY satırını doldurup bu betiği yeniden çalıştır."
    echo "Kurum içi model anahtar istemiyorsa LLM_API_KEY=yok yaz."
    exit 1
  fi
  if [ "${1:-}" != "--internetsiz" ] && [ "$(setting LLM_API_KEY)" != yok ]; then
    status=$(key_status)
    while [ "$status" = 401 ]; do
      echo "Bu API anahtarı kabul edilmedi (401). Eksik ya da yanlış kopyalanmış olabilir."
      [ -t 0 ] || { echo ".env dosyasında LLM_API_KEY satırını düzeltip yeniden çalıştır."; exit 1; }
      ask_key
      [ -n "$key" ] || exit 1
      status=$(key_status)
    done
    case "$status" in
      2??) echo "API anahtarı çalışıyor." ;;
      000) echo "Uyarı: dil modelinin adresine ulaşılamadı, anahtar denetlenemedi." ;;
      *) echo "Uyarı: anahtar denetlenemedi (yanıt $status)." ;;
    esac
  fi ;;
esac

# Uygulama zaten açıksa bellek ve port ona aittir; denetim yalnızca kapalıyken yapılır.
if [ -z "$(docker compose ps -q --status running web)" ]; then
  # Ölçülen en yüksek kullanım 5,5-6 GB. 4 GB'lık Docker'da arama modelleri ya da belge okuma yarıda kesilir.
  memory=$(docker info --format '{{.MemTotal}}')
  if [ "$memory" -lt 5800000000 ] && [ "$(setting EMBED_COPIES)" != 0 ] && [ "${DENETIMSIZ:-}" != 1 ]; then
    echo "Docker'a ayrılan bellek $((memory / 1000000000)) GB; en az 6 GB, tercihen 8 GB gerekir. Bilgisayarda 16 GB bellek önerilir."
    echo "macOS: Docker Desktop > Settings > Resources > Memory. Windows: README, Windows bölümü."
    echo "Yine de denemek için: DENETIMSIZ=1 ./baslat.sh"
    exit 1
  fi
  free=$(df -Pk . | awk 'NR == 2 { print int($4 / 1000000) }')
  if [ ! -e models/docling/.tamam ] && [ "$free" -lt 12 ] && [ "${DENETIMSIZ:-}" != 1 ]; then
    echo "Boş disk alanı $free GB; ilk kurulum için yaklaşık 12 GB gerekir. Yer açıp yeniden çalıştır."
    echo "Yine de denemek için: DENETIMSIZ=1 ./baslat.sh"
    exit 1
  fi
  if command -v curl >/dev/null; then
    # Bağlantı kurulabiliyorsa port doludur; karşıdaki programın yanıt vermesi gerekmez.
    busy() { [ "$(curl -s --noproxy '*' -m 2 -o /dev/null -w '%{time_connect}' "http://127.0.0.1:$1/" | tr -d '0.,')" != "" ]; }
    first=${WEB_PORT:-$(setting WEB_PORT)}; first=${first:-8080}; free_port=$first
    while busy "$free_port" && [ "$free_port" -lt $((first + 20)) ]; do free_port=$((free_port + 1)); done
    if [ "$free_port" != "$first" ]; then
      echo "$first portunu başka bir program kullanıyor; uygulama $free_port portunda açılacak."
      save WEB_PORT "$free_port"
      [ -z "${WEB_PORT:-}" ] || export WEB_PORT="$free_port"
    fi
  fi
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
  echo "Kuruluyor. İlk seferde birkaç GB indiği için uzun sürer; sonraki açılışlar saniyeler alır."
  # Hazır pakette compose.yaml'ın derleme satırları yoktur (paketle.sh); görüntüler indirilir.
  if grep -q '^ *build:' compose.yaml; then docker compose build; else docker compose pull; fi
  docker compose up -d --wait
fi

users=$(docker compose exec -T postgres psql -U postgres -d belge -tAc "SELECT count(*) FROM users")
if [ "$users" = "0" ]; then
  echo
  echo "Örnek kullanıcılar. Parolalar yalnızca şimdi görünür:"
  docker compose run --rm -T migrate python -m app.users 2>/dev/null || {
    echo "Kullanıcılar oluşturulamadı. Nedeni görmek için: docker compose run --rm migrate python -m app.users"; exit 1; }
else
  echo
  echo "Kullanıcılar zaten var. Parolayı unuttuysan yenile: docker compose run --rm migrate python -m app.users ayse \"Ayşe Yılmaz\""
fi

port=${WEB_PORT:-$(setting WEB_PORT)}
echo
echo "Hazır: http://localhost:${port:-8080}"
echo "Kapatmak için (veriler kalır): docker compose stop"
