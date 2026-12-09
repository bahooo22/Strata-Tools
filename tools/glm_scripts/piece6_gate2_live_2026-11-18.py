"""Гейт 2 куска 6: служебный смоук формата строки замера на живом llama-server (D: SSD).

Это НЕ замер: pp/tg из смоука в свод не попадают, цель одна - доказать, что живой прогон
несёт все восемь полей носителя. Единственное GPU-прикосновение плана jagged-cove-robin,
разрешение на куска 6 получено 18.11 ("править и принимать").

Префлайт обязан отказать, если стенд занят: движки/компиляция/очереди, порт, окно сборки в
build-windows.txt. Журнал E:/tmp/dialog-llama.log сохраняется ДО запуска: скрипт открывает
его на запись и стёр бы прежние съёмки.

Режимы: --preflight (только меры, GPU не трогать), по умолчанию - меры, прогон, проверка.
Коды выхода: 0 - смоук принят, 1 - находки в формате строки, 2 - проверка не состоялась,
3 - отказ по носителю модели (не SSD), 4 - стенд занят, прогон не начат.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import shutil
import socket
import subprocess
import sys
import time

STAND = pathlib.Path(r"C:\Projects\Strata-3060Ti")
BENCH = STAND / "docs" / "scripts" / "research" / "bench_dialog.py"
SERIES = STAND / "docs" / "scripts" / "research" / "series_report.py"
DETECT_DIR = STAND / "engine" / "packaging" / "kit"
MODEL_SSD = "D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"
LOG = pathlib.Path(r"E:\tmp\dialog-llama.log")
GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-18_session")
WINDOWS = STAND / "artifacts" / "build-windows.txt"
PORT = 8898
CARRIER = ("exe", "args", "model_path", "disk", "env", "engine_commit", "llama_commit",
           "ram_free_gib")
BUSY = ("nvcc.exe", "cicc.exe", "cl.exe", "link.exe", "llama-server.exe", "strata-q36.exe",
        "strata.exe", "ptxas.exe")
OUT: list[str] = []
FAILS: list[str] = []


def say(line: str) -> None:
    OUT.append(line)
    print(line, flush=True)


def tasklist(names: tuple[str, ...]) -> list[str]:
    alive = []
    for name in names:
        proc = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {name}"],
                              capture_output=True, text=True, errors="replace")
        if name.lower() in (proc.stdout or "").lower():
            alive.append(name)
    return alive


def port_free(port: int) -> bool | None:
    """True - порт свободен (bind удался), False - занят адресом, None - иная причина отказа."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", port))
        return True
    except OSError as e:
        return False if e.errno == 10048 else None


def gpu_apps() -> list[str]:
    proc = subprocess.run(["nvidia-smi", "--query-compute-apps=pid,process_name",
                           "--format=csv,noheader"], capture_output=True, text=True,
                          errors="replace")
    if proc.returncode:
        return []
    return [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]


def preflight() -> int:
    say("== префлайт гейта 2 ==")
    sys.path.insert(0, str(DETECT_DIR))
    import detect
    disk = detect.disk_of(MODEL_SSD)
    ram = detect.probe_ram([])
    say("носитель модели: " + json.dumps(disk, ensure_ascii=False))
    say(f"ОЗУ свободно: {ram.get('avail_gib')} ГиБ, загружено {ram.get('load_percent')} %")
    if disk.get("media") != "SSD":
        say(f"ОТКАЗ: media={disk.get('media')} - с моделью не на SSD прогон запрещён (приказ 18.11)")
        return 3
    alive = tasklist(BUSY)
    if alive:
        FAILS.append(f"стенд занят: {alive}")
    engine_apps = [a for a in gpu_apps() if re.search(r"(llama|strata|cuda)", a, re.I)]
    say(f"процессы движков/сборки: {alive or 'нет'}; вычислений на GPU с именем движка: "
        f"{engine_apps or 'нет'}")
    pf = port_free(PORT)
    say(f"порт {PORT}: " + ("свободен" if pf is True else ("занят" if pf is False else
        "не проверен (bind дал иную ошибку)")))
    if pf is False:
        FAILS.append(f"порт {PORT} занят - прогон был бы не одиночным")
    if pf is None:
        FAILS.append(f"порт {PORT} не проверен - нельзя доказать одиночность прогона")
    if WINDOWS.is_file():
        text = WINDOWS.read_text(encoding="utf-8", errors="replace").splitlines()
        say(f"окна сборки ({WINDOWS.name}, последних 3 строки): {text[-3:]}")
    if not BENCH.is_file() or not SERIES.is_file() or not pathlib.Path(MODEL_SSD).is_file():
        say("ПРОВАЛ: нет носителя прогона или модели - проверка не состоялась")
        return 2
    if FAILS:
        say("ОТКАЗ: стенд занят, прогон не начат")
        for f in FAILS:
            say("  ПРОВАЛ: " + f)
        return 4
    return 0


def save_journal() -> pathlib.Path | None:
    if not LOG.is_file():
        say(f"журнала {LOG} нет - сохранять нечего, его создаст прогон")
        return None
    dst = GLM / "dialog-llama.pre-gate2.log"
    shutil.copy2(LOG, dst)
    say(f"журнал сохранён до запуска: {dst.name} ({dst.stat().st_size} Б)")
    return dst


def run_smoke() -> tuple[int, str]:
    cmd = [sys.executable, "-X", "utf8", str(BENCH), "--model", MODEL_SSD, "--ctx", "8192",
           "--fill", "2048", "--ncmoe", "8", "--n", "8", "--turns", "1", "--port", str(PORT),
           "--tag", "piece6-smoke"]
    say("команда: " + " ".join(cmd))
    t0 = time.time()
    proc = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=1800)
    say(f"bench_dialog rc={proc.returncode} за {time.time() - t0:.1f} с")
    return proc.returncode, (proc.stdout or "") + "\n" + (proc.stderr or "")


def check_journal(text: str) -> None:
    say("== проверка живого журнала смоука ==")
    lines = [ln for ln in text.splitlines() if ln.strip().startswith("{")]
    say(f"строк JSONL: {len(lines)}")
    if not lines:
        FAILS.append("смоук не вывел ни одной записи - контроль формата не состоялся")
        return
    journal = GLM / "piece6-smoke-journal.jsonl"
    journal.write_text("\n".join(lines) + "\n", encoding="utf-8")
    for i, ln in enumerate(lines, 1):
        data = json.loads(ln)
        missing = [k for k in CARRIER if k not in data or data[k] is None]
        disk = data.get("disk") or {}
        say(f"ход {i}: полей носителя {len(CARRIER) - len(missing)} из 8 "
            f"drive={disk.get('drive')} media={disk.get('media')} bus={disk.get('bus')} "
            f"free_gib={disk.get('free_gib')} ram_free_gib={data.get('ram_free_gib')} "
            f"exe={pathlib.PurePath(data.get('exe') or '').name} args={len(data.get('args') or [])} "
            f"engine={data.get('engine_commit')} llama={data.get('llama_commit')} "
            f"pp={data.get('pp')} tg={data.get('tg')} prompt_n={data.get('prompt_n')}"
            + (f" ПРОПУЩЕНО: {missing}" if missing else ""))
        if missing:
            FAILS.append(f"ход {i}: нет полей носителя {missing}")
    say(f"носитель журнала: glm/2026-11-18_session/{journal.name} ({journal.stat().st_size} Б)")
    proc = subprocess.run([sys.executable, "-X", "utf8", str(SERIES), str(journal),
                           "--need-carrier"], capture_output=True, text=True, errors="replace")
    say(f"живой журнал через series_report --need-carrier: rc={proc.returncode}")
    if proc.returncode:
        for l in (proc.stdout + proc.stderr).splitlines()[-6:]:
            say("  " + l)
        FAILS.append("живой журнал со смоуком не принят меркой носителя")
    nodisk = GLM / "piece6-smoke-journal-nodisk.jsonl"
    stripped = [{k: v for k, v in json.loads(ln).items() if k != "disk"} for ln in lines]
    nodisk.write_text("\n".join(json.dumps(d, ensure_ascii=False) for d in stripped) + "\n",
                      encoding="utf-8")
    proc = subprocess.run([sys.executable, "-X", "utf8", str(SERIES), str(nodisk),
                           "--need-carrier"], capture_output=True, text=True, errors="replace")
    say(f"саботаж на копии ЖИВОГО журнала (убран disk): rc={proc.returncode}")
    for l in (proc.stdout + proc.stderr).splitlines():
        if "disk" in l or "носитель" in l or "ПРОВАЛ" in l:
            say("  " + l)
    if proc.returncode == 0 or "disk" not in proc.stdout + proc.stderr:
        FAILS.append("саботаж на копии живого журнала не пойман")


def finish(rc_gate2: int) -> int:
    if rc_gate2 == 1:
        FAILS.append("живой прогон дал rc=1 (сервер не поднялся) - формат не доказан")
    say("ИТОГ: провалов=" + str(len(FAILS)))
    for f in FAILS:
        say("  ПРОВАЛ: " + f)
    GLM.mkdir(parents=True, exist_ok=True)
    (GLM / "piece6-gate2-live.txt").write_text("\n".join(OUT) + "\n", encoding="utf-8")
    say(f"носитель гейта 2: glm/2026-11-18_session/piece6-gate2-live.txt")
    return 1 if FAILS else 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--preflight", action="store_true", help="только меры, GPU не трогать")
    a = ap.parse_args()
    rc = preflight()
    if a.preflight:
        say("режим --preflight: прогон не запускался")
        say("ИТОГ: провалов=" + str(len(FAILS)))
        for f in FAILS:
            say("  ПРОВАЛ: " + f)
        return rc
    if rc:
        return rc
    save_journal()
    rc2, text = run_smoke()
    if rc2:
        say(text[-1500:])
    check_journal(text)
    return finish(rc2)


if __name__ == "__main__":
    sys.exit(main())
