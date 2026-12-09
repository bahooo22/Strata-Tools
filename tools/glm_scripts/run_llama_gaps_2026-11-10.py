r"""Очередь llama-форка: достроить дерево, снять отпечаток бинарей, дозакрыть недостающие точки.

    python -X utf8 run_llama_gaps_2026-11-10.py            # всё
    python -X utf8 run_llama_gaps_2026-11-10.py --only 1   # только сборка+отпечаток
    python -X utf8 run_llama_gaps_2026-11-10.py --only 2,3

Почему пометка параметров важна: артефакты llama 08.11/09.11 не сохраняли --n-cpu-moe, поэтому
точку нельзя ни воспроизвести, ни опровергнуть. live_llama_128k.py теперь пишет ncmoe/ctx/bin в
каждую запись, и все точки этой очереди снимаются уже с доказуемым набором.

Порядок окон — от дешёвых к дорогим, серия останавливается на первом FAILED: вторая точка на
том же GPU после обвала только добавит шума. Третьи повторы — по правилу «разброс > 20 %».

Перед первым шагом стоит гейт праздности GPU: очередь проверяет порты из harness/config, точки
serve и 8121-8136 (scratch-порты A/B) и при живом сервере выходит с rc=2, а не начинает второй
прогон поверх первого. `--dry-run` печатает вердикт гейта и план, не трогая ни GPU, ни компилятор.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import pathlib
import socket
import subprocess
import sys

ROOT = pathlib.Path(r"C:\Projects\Strata-3060Ti")
LLAMA = ROOT / "llama-master"
BUILD = LLAMA / "build-master"
BIN = BUILD / "bin"
VS = pathlib.Path(r"F:\Program Files\Microsoft Visual Studio\18\Professional")
PY = ROOT / "engine" / ".venv" / "Scripts" / "python.exe"
GRID = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\llama_grid.py")
CONFIG = ROOT / "harness" / "config"
SESSION = pathlib.Path(rf"E:\eXample\Documents\Source\Github\_work_with_llm\glm\{dt.date.today():%Y-%m-%d}_session")
WINDOWS = "64k,80k,96k,128k,160k"
MODELS = {
    "heretic-q4km": r"D:\Strata\models\llmfan46\Qwen3.6-35B-A3B-uncensored-heretic-Q4_K_M.gguf",
    "hauhaucs-iq4xs": r"D:\Strata\models\HauhauCS\Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive-IQ4_XS.gguf",
    "ud-iq3s": r"D:\Strata\models\Qwen3.6-35B-A3B-UD-IQ3_S.gguf",
}
PASSES = {"heretic-q4km": 2, "hauhaucs-iq4xs": 2, "ud-iq3s": 1}


def busy_ports() -> list[int]:
    """Все порты, на которых может стоять GPU-прогон: из harness/config плюс точки вне профилей.

    Один GPU выдерживает один прогон: llama-сервер, запущенный поверх Strata-A/B, искажает и pp, и
    tg обеих сторон, а в журнале это выглядит как «оптимизация не дала эффекта». Список руками уже
    однажды устарел, поэтому порты читаются из конфигов, которые читает сам движок прогонов.

    Плюс 8121-8136: варианты A/B (`ab_ud_profile_2026-11-10.py`) пишут scratch-конфиги в E:\tmp, а не
    в harness/config, и по одному только конфигу их сервер в гейте не виден.
    """
    ports = {8081, 8095} | set(range(8121, 8137))
    for path in CONFIG.glob("*.json"):
        try:
            port = json.loads(path.read_text(encoding="utf-8")).get("port")
        except (json.JSONDecodeError, OSError):
            continue
        if isinstance(port, int):
            ports.add(port)
    return sorted(ports)


def idle() -> list[int]:
    live = []
    for p in busy_ports():
        with socket.socket() as s:
            s.settimeout(0.3)
            if s.connect_ex(("127.0.0.1", p)) == 0:
                live.append(p)
    return live


def sh(cmd, cwd=None) -> int:
    print("$", " ".join(str(c) for c in cmd), flush=True)
    # UTF-8 подпроцессу принудительно: без этого llama_grid.py печатает русские строки в cp1251
    # и журнал очереди перестаёт быть валидным UTF-8.
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    return subprocess.run([str(c) for c in cmd], cwd=str(cwd) if cwd else None, env=env).returncode


# Инструмент берётся из engine\.venv: cmake и ninja лежат там и в PATH их нет. Ночная цепь
# 2026-11-10 встала на rc=9009 («команда не найдена») именно потому, что прежняя версия build()
# генерировала батник со словом `cmake`: vcvars64 даёт cl, но не cmake. Пути — через E:-ссылку на
# C:\Projects\Strata-3060Ti, чтобы батник не зависел от буквы диска.
BAT_TMPL = """\
@echo off
setlocal
set "ENGINE={engine}"
set "BUILD={build}"
set "VS_DIR={vs}"
set "CUDA_DIR={cuda}"
set "CMAKE=%ENGINE%\\.venv\\Lib\\site-packages\\cmake\\data\\bin\\cmake.exe"
if not exist "%CMAKE%" echo [bat] cmake not found: %CMAKE% && exit /b 127
if not exist "%BUILD%\\build.ninja" echo [bat] no cmake configuration in %BUILD% && exit /b 126
call "%VS_DIR%\\VC\\Auxiliary\\Build\\vcvars64.bat" >nul
if errorlevel 1 exit /b 1
set "PATH=%CUDA_DIR%\\bin;%ENGINE%\\.venv\\Scripts;%PATH%"
"%CMAKE%" --build "%BUILD%" --target llama-server llama-cli -j 4
exit /b %errorlevel%
"""


def build() -> int:
    bat = SESSION / "llama_build_now.bat"
    bat.write_text(BAT_TMPL.format(
        engine=r"E:\eXample\Documents\Source\Github\Strata-3060Ti\engine",
        build=r"E:\eXample\Documents\Source\Github\Strata-3060Ti\llama-master\build-master",
        vs=str(VS), cuda=r"F:\CUDA\cuda-13.3").replace("\n", "\r\n"), encoding="ascii")
    rc = sh(["cmd", "/c", str(bat)])
    print(f"[build] rc={rc}")
    return rc


def fingerprint() -> int:
    out = SESSION / "llama-bin-sha.json"
    data = {"head": subprocess.run(["git", "-C", str(LLAMA), "rev-parse", "HEAD"],
                                   capture_output=True, text=True).stdout.strip(),
            "built_at": dt.datetime.now().isoformat(timespec="seconds"), "files": {}}
    for name in ("ggml-cuda.dll", "llama-server.exe", "llama-server-impl.dll", "llama-cli.exe"):
        p = BIN / name
        if not p.exists():
            print(f"[WARN] нет {name}")
            continue
        data["files"][name] = {"sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                               "mtime": dt.datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec="seconds")}
        print(f"[SHA] {name}: {data['files'][name]['sha256'][:16]} {data['files'][name]['mtime']}")
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"отпечаток -> {out}")
    return 0


def grid(family: str) -> int:
    model = pathlib.Path(MODELS[family])
    if not model.exists():
        print(f"[FAIL] нет модели {model}")
        return 1
    return sh([PY, GRID, "--family", family, "--model", str(model),
              "--windows", WINDOWS, "--passes", str(PASSES[family])])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="номера шагов через запятую: 1=сборка+SHA, 2..4=сетки")
    ap.add_argument("--dry-run", action="store_true",
                    help="только гейт и план: GPU и компилятор не трогать")
    a = ap.parse_args()
    want = {s.strip() for s in a.only.split(",") if s.strip()}
    steps = [("1", "сборка llama-server/llama-cli", build),
             ("1", "отпечаток бинарей", fingerprint)] + \
            [(str(i + 2), f"сетка llama {f}", lambda f=f: grid(f))
             for i, f in enumerate(["heretic-q4km", "hauhaucs-iq4xs", "ud-iq3s"])]
    live = idle()
    if live:
        print(f"[GATE] GPU занят: слушаются порты {live}; llama-очередь не запущена")
        return 2
    print(f"[GATE] GPU свободен: проверено {len(busy_ports())} портов")
    if a.dry_run:
        for num, title, _ in steps:
            if not want or num in want:
                print(f"  шаг {num}: {title}")
        return 0
    for i, (num, title, fn) in enumerate(steps, start=1):
        if want and num not in want:
            continue
        print(f"\n===== шаг {num}.{i - 2}: {title} =====", flush=True)
        rc = fn()
        if rc:
            print(f"[STOP] {title}: rc={rc}")
            return rc
    print("\nочередь llama завершена")
    return 0


if __name__ == "__main__":
    sys.exit(main())
