#!/bin/sh
# Kullanıcıya gönderilecek ZIP'i üretir: depodaki sürüm, ama görüntüler derlenmez, hazır iner.
#   ./paketle.sh ghcr.io/kullanici/ragplatform- v1 belge-analiz-v1.zip
# Görüntüler aynı ad ve sürümle önceden yüklenmiş olmalıdır (.github/workflows/paket.yml).
set -eu
cd "$(dirname "$0")"
[ $# = 3 ] || { sed -n '2,4p' "$0"; exit 1; }
prefix=$1 version=$2
case "$3" in /*) out=$3 ;; *) out=$PWD/$3 ;; esac
rm -f "$out"

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir "$work/belge-analiz"
git archive "${KAYNAK:-HEAD}" | tar -x -C "$work/belge-analiz"
cd "$work/belge-analiz"
for file in compose.yaml compose.airgap.yaml; do
  sed -e '/^ *build:/d' -e "s#image: belge-analiz-\\([a-z]*\\)\$#image: ${prefix}\\1:${version}#" "$file" > "$file.yeni"
  mv "$file.yeni" "$file"
done
! grep -n 'image: belge-analiz-' compose.yaml compose.airgap.yaml || { echo "Görüntü adı değişmedi."; exit 1; }
rm -rf .github paketle.sh
cd ..
zip -qr "$out" belge-analiz
echo "Hazır: $out"
