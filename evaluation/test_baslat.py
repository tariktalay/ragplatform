"""Başlatıcıların (baslat.sh, baslat.ps1, baslat.cmd) Docker'sız sınanabilen yolları. Docker'ın yerinde sahte_docker.py durur.

Windows'ta baslat.cmd ve Windows PowerShell 5.1, başka yerde baslat.sh ve kuruluysa pwsh koşar. Yalnızca pytest ister.
"""
import os
import re
import shutil
import socket
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
WINDOWS = os.name == "nt"
LAUNCHERS = ["cmd"] if WINDOWS else ["sh", "pwsh"]


@pytest.fixture(params=LAUNCHERS)
def install(request, tmp_path):
    if request.param == "pwsh" and not shutil.which("pwsh"):
        pytest.skip("pwsh kurulu değil")
    folder = tmp_path / "Yeni klasör ığş"  # boşluk ve Türkçe harf
    folder.mkdir()
    for name in ("baslat.sh", "baslat.ps1", "baslat.cmd", "compose.yaml", ".env.example"):
        shutil.copy(ROOT / name, folder)
    (folder / "models/docling").mkdir(parents=True)
    (folder / "models/docling/.tamam").touch()  # disk denetimi bu makineye bağlı kalmasın
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    stub = Path(__file__).parent / "sahte_docker.py"
    if WINDOWS:
        (bin_dir / "docker.cmd").write_text(f'@"{sys.executable}" "{stub}" %*\r\n')
    else:
        (bin_dir / "docker").write_text(f'#!/bin/sh\nexec "{sys.executable}" "{stub}" "$@"\n')
        (bin_dir / "open").write_text("#!/bin/sh\nexit 1\n")  # macOS'ta gerçek Docker'ı açmasın
        for f in bin_dir.iterdir():
            f.chmod(0o755)
    log = tmp_path / "docker.log"

    def run(key="yok", **env):
        example = (ROOT / ".env.example").read_text(encoding="utf-8")
        (folder / ".env.example").write_bytes(example.replace("LLM_API_KEY=\n", f"LLM_API_KEY={key}\n", 1)
                                              .replace("WEB_PORT=8080", f"WEB_PORT={free_port()}").encode())
        command = {"sh": ["sh", "baslat.sh"], "cmd": ["cmd", "/c", "baslat.cmd"],
                   "pwsh": ["pwsh", "-NoProfile", "-File", "baslat.ps1"]}[request.param]
        clean = {k: v for k, v in os.environ.items() if k not in ("WEB_PORT", "COMPOSE_PROJECT_NAME", "DENETIMSIZ")}
        if WINDOWS:  # kurulu Docker Desktop'ı açmasın
            clean["LOCALAPPDATA"] = clean["PROGRAMFILES"] = str(tmp_path)
        run.env = clean | {"PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}", "SAHTE_GUNLUK": str(log), "CI": "1", **env}
        done = subprocess.run(command, cwd=folder, stdin=subprocess.DEVNULL, capture_output=True, timeout=120, env=run.env)
        return done.returncode, (done.stdout + done.stderr).decode("utf-8", "replace")

    run.folder, run.log = folder, log
    run.setting = lambda name: re.search(f"(?m)^{name}=(.*)$", (folder / ".env").read_text(encoding="utf-8")).group(1)
    return run


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_first_install(install):
    code, out = install()
    assert code == 0, out
    assert "Giriş: kullanıcı adına da parolaya da ismini yaz." in out and "Hazır: http://localhost:" in out
    raw = (install.folder / ".env").read_bytes()
    assert b"\r" not in raw and not raw.startswith(b"\xef\xbb\xbf")
    passwords = {install.setting(n) for n in ("POSTGRES_PASSWORD", "APP_DB_PASSWORD", "RUNNER_DB_PASSWORD", "WORKER_DB_PASSWORD")}
    assert len(passwords) == 4 and all(re.fullmatch(r"[A-Za-z0-9]{32,}", p) for p in passwords)
    assert install.setting("TEI_TAG") == "cpu-1.10"
    # Yazılmayan satırlar olduğu gibi kalır
    changed = ("PASSWORD=",)
    keep = lambda text: [x for x in text.splitlines() if not any(c in x for c in changed)]  # noqa: E731
    assert keep(raw.decode()) == keep((install.folder / ".env.example").read_text(encoding="utf-8"))


def test_second_run_keeps_settings(install):
    install()
    before = (install.folder / ".env").read_bytes()
    code, out = install(SAHTE_ESKI_VERI="1")
    assert code == 0 and "Hazır:" in out
    assert (install.folder / ".env").read_bytes() == before


def test_arm_gets_arm_search_image(install):
    install(SAHTE_ISLEMCI="aarch64")
    assert install.setting("TEI_TAG") == "cpu-arm64-1.10"


def test_arm_gets_arm_search_image_with_a_hand_made_env(install):
    """.env'i önceden kendisi hazırlayan da doğru görüntüyü almalı."""
    install()
    assert install.setting("TEI_TAG") == "cpu-1.10"
    install(SAHTE_ISLEMCI="aarch64")
    assert install.setting("TEI_TAG") == "cpu-arm64-1.10"


def test_second_install_keeps_its_own_name(install):
    """Ad yalnızca ilk komutta kalsaydı sonraki docker compose komutları öteki kurulumun servislerine giderdi."""
    assert install(COMPOSE_PROJECT_NAME="belge-yeni")[0] == 0
    assert install.setting("COMPOSE_PROJECT_NAME") == "belge-yeni"


def test_package_pulls_instead_of_building(install):
    install()
    assert "compose build" in install.log.read_text(encoding="utf-8")
    compose = install.folder / "compose.yaml"
    compose.write_text(re.sub(r"(?m)^ *build:.*\n", "", compose.read_text(encoding="utf-8")), encoding="utf-8")
    install.log.unlink()
    assert install()[0] == 0
    calls = install.log.read_text(encoding="utf-8")
    assert "compose pull" in calls and "compose build" not in calls


@pytest.mark.parametrize("env, message", [
    ({"SAHTE_KAPALI": "1"}, "failed to connect to the docker API"),
    ({"SAHTE_ESKI_VERI": "1"}, "önceki kurulumun veritabanı duruyor"),
    ({"SAHTE_BELLEK": "4100000000"}, "Docker'a ayrılan bellek 4 GB"),
    ({"key": ""}, "Dil modeli anahtarı boş"),
])
def test_stops_before_downloading(install, env, message):
    code, out = install(**env)
    assert code == 1 and message in out, out
    assert not re.search("compose (pull|build|up)", install.log.read_text(encoding="utf-8"))


@pytest.mark.parametrize("step", ["build", "up"])
def test_docker_failure_is_not_reported_as_ready(install, step):
    code, out = install(SAHTE_HATA=step)
    assert code != 0 and "Hazır:" not in out


def test_low_memory_can_be_overridden(install):
    assert install(SAHTE_BELLEK="4100000000", DENETIMSIZ="1")[0] == 0


def test_busy_port_moves_to_a_free_one(install):
    install()
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen()
        port = s.getsockname()[1]
        env = install.folder / ".env"
        env.write_bytes(re.sub(rb"(?m)^WEB_PORT=.*$", b"WEB_PORT=%d" % port, env.read_bytes()))
        code, out = install()
    assert code == 0 and int(install.setting("WEB_PORT")) > port
    assert f"http://localhost:{install.setting('WEB_PORT')}" in out


@pytest.mark.skipif(WINDOWS, reason="pty yok")
@pytest.mark.parametrize("typed, expected", [
    (["http://localhost:9/v1/chat/completions", "", "qwen3:8b", ""], ("http://localhost:9/v1", "qwen3:8b", "")),  # yerel model: anahtarsız; boş model adı yeniden sorulur
    (["", "", "yok"], None),  # Enter: örnek ayar olduğu gibi kalır
])
def test_first_run_asks_for_address_model_and_key(install, typed, expected):
    import pty

    install()  # klasörü ve sahte docker'ı hazırlar
    (install.folder / ".env").unlink()
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    (install.folder / ".env.example").write_text(example.replace("WEB_PORT=8080", f"WEB_PORT={free_port()}"), encoding="utf-8")
    ours, theirs = pty.openpty()
    run = subprocess.Popen(["sh", "baslat.sh"], cwd=install.folder, env=install.env, stdin=theirs, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    os.write(ours, "".join(line + "\n" for line in typed).encode())
    out = run.communicate(timeout=60)[0].decode()
    assert run.returncode == 0 and "Hazır:" in out, out
    sample = tuple(re.search(f"(?m)^{n}=(.*)$", example).group(1) for n in ("LLM_BASE_URL", "LLM_MODEL"))
    assert tuple(install.setting(n) for n in ("LLM_BASE_URL", "LLM_MODEL", "LLM_API_KEY")) == (expected or (*sample, "yok"))


@pytest.mark.skipif(not WINDOWS, reason="yalnızca Windows")
def test_windows_container_mode_is_explained(install):
    code, out = install(SAHTE_ISLETIM="windows")
    assert code == 1 and "Switch to Linux containers" in out


@pytest.mark.skipif(not WINDOWS, reason="yalnızca Windows")
def test_started_from_inside_the_zip(install):
    (install.folder / "baslat.ps1").unlink()
    code, out = install()
    assert code == 1 and "ZIP" in out


@pytest.mark.skipif(not os.environ.get("CANLI"), reason="sağlayıcıya geçersiz anahtarla bir istek atar; CANLI=1 ile koşar")
def test_wrong_key_is_caught(install):
    code, out = install(key="gecersiz-deneme")
    assert code == 1 and "401" in out, out
    assert not re.search("compose (pull|build|up)", install.log.read_text(encoding="utf-8"))
