"""Başlatıcıların hata yollarını sınamak için sahte `docker`. Hiçbir kapsayıcı açmaz; yanıtları ortamdan alır.

SAHTE_BELLEK (bayt), SAHTE_KAPALI=1, SAHTE_ISLETIM=windows, SAHTE_ESKI_VERI=1, SAHTE_KULLANICI (sayı), SAHTE_HATA=pull|build|up
Çağrılar SAHTE_GUNLUK dosyasına yazılır.
"""
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
args = sys.argv[1:]
line = " ".join(args)
env = os.environ.get
if env("SAHTE_GUNLUK"):
    with open(env("SAHTE_GUNLUK"), "a", encoding="utf-8") as f:
        f.write(line + "\n")

if args[:1] == ["info"]:
    if env("SAHTE_KAPALI"):
        sys.exit("failed to connect to the docker API")
    for field, value in (("MemTotal", env("SAHTE_BELLEK", "8319438848")), ("Architecture", env("SAHTE_ISLEMCI", "x86_64")),
                         ("OSType", env("SAHTE_ISLETIM", "linux")), ("ServerVersion", "29.0.0")):
        if field in line:
            print(value)
elif args[:2] == ["volume", "inspect"]:
    sys.exit(0 if env("SAHTE_ESKI_VERI") else 1)
elif args[:2] == ["compose", "version"]:
    print("Docker Compose version v5")
elif args[:1] == ["compose"] and args[1] in ("pull", "build", "up"):
    print("Container ilerleme satırı", file=sys.stderr)  # gerçek docker ilerlemeyi stderr'e yazar
    sys.exit(1 if env("SAHTE_HATA") == args[1] else 0)
elif "psql" in args:
    print(env("SAHTE_KULLANICI", "0"))
elif "app.users" in args:
    print("ayse  deneme-parola")
