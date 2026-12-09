"""Наблюдатель за фоновой парой SSD-прогонов: живость, порт, GPU, размеры носителей.

Нужен потому, что 18.11 прогон остался без родителя: llama-server живёт, а Python-носитель,
который ждёт /completion, мог погибнуть - тогда журнал так и останется нулевым, и «прогон был»
нельзя ни подтвердить, ни опровергнуть по одному файлу (память 16.11: живость мерить процессами,
mtime журнала врёт из-за буферизации).

tasklist вызывается из Python, а не из Git Bash: в Git Bash `/FO` превращается в путь и команда
молча ничего не находит - ложное «процессов нет».

Коды выхода: 0 - есть живой носитель прогона (python с bench_dialog или piece8);
1 - прогонов нет, но жив чужой/осиротевший сервер; 2 - ни носителя, ни сервера.
"""
from __future__ import annotations

import csv
import pathlib
import socket
import subprocess
import sys

TMP = pathlib.Path(r"E:\tmp")
PORT = 8898
WATCH = ("llama-server.exe", "strata-q36.exe", "python.exe", "cl.exe", "link.exe", "cmake.exe",
         "ninja.exe", "nvcc.exe")
CARRIER = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-18_session")


def sh(args: list[str]) -> tuple[int, str]:
    p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return p.returncode, (p.stdout + p.stderr).strip()


def processes() -> list[str]:
    """Строки «имя, pid, RAM, кусок командной строки» для интересующих процессов.

    Разбор через csv.DictReader: wmic /FORMAT:CSV сам решает порядок колонок (алфавитный),
    поэтому позиционный split() тут ненадёжен, а запятые внутри командной строки кавычатся.
    """
    rc, out = sh(["wmic", "process", "get", "Name,ProcessId,WorkingSetSize,CommandLine", "/FORMAT:CSV"])
    if rc or "Name" not in out:
        rc2, out2 = sh(["tasklist", "/FO", "CSV", "/NH"])
        if rc2:
            return [f"wmic и tasklist оба не сдались rc={rc}/{rc2}"]
        rows = [f"{l.split(',')[0].strip(chr(34))} pid={l.split(',')[1].strip(chr(34))} "
                f"ram={l.split(',')[3].strip(chr(34))} cmd=(wmic не сдался, командной строки нет)"
                for l in out2.splitlines() if any(w.lower() in l.lower() for w in WATCH)]
        return rows[:40]
    rows = []
    for rec in csv.DictReader(out.splitlines()):
        name = (rec.get("Name") or "").strip()
        if not name or not any(w.lower() == name.lower() for w in WATCH):
            continue
        cmd = (rec.get("CommandLine") or "").replace("\n", " ")
        if not any(w.lower() in cmd.lower() for w in ("bench_dialog", "piece8", "llama-server",
                                                     "strata-q36", "cl.exe", "link.exe",
                                                     "cmake", "ninja", "nvcc")):
            continue
        ws = (rec.get("WorkingSetSize") or "?").strip()
        try:
            ws_gib = f"{int(ws) / 2**30:.2f} ГиБ"
        except ValueError:
            ws_gib = ws
        rows.append(f"{name} pid={(rec.get('ProcessId') or '?').strip()} ram={ws_gib} cmd={cmd[:150]}")
    return rows[:40]


def port_open(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(2)
        return s.connect_ex(("127.0.0.1", port)) == 0


def main() -> int:
    print("== процессы стенда (имя, pid, RAM, командная строка) ==")
    rows = processes()
    for r in rows:
        print("  " + r)

    print(f"\n== порт {PORT}: {'ОТВЕЧАЕТ (сервер жив)' if port_open(PORT) else 'закрыт'} ==")
    rc, gpu = sh(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used,memory.total",
                  "--format=csv,noheader"])
    print(f"  GPU: {gpu if rc == 0 else f'nvidia-smi rc={rc}: {gpu[:120]}'}")

    print("\n== носители пары ==")
    for name in ("ssd-cw-1.jsonl", "ssd-cw-1.err.txt", "ssd-cw-2.jsonl", "ssd-cw-2.err.txt"):
        f = TMP / name
        if not f.is_file():
            print(f"  {name}: НЕТ")
            continue
        n = len([l for l in f.read_text(encoding="utf-8", errors="replace").splitlines() if l.strip()])
        print(f"  {name}: {f.stat().st_size} Б, непустых строк {n}")
    rep = CARRIER / "piece8-ssd-coldwarm.txt"
    print(f"  piece8-ssd-coldwarm.txt: {rep.stat().st_size if rep.is_file() else 'НЕТ'} Б")

    log = TMP / "dialog-llama.log"
    if log.is_file():
        lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
        print(f"\n== dialog-llama.log: {len(lines)} строк, {log.stat().st_size} Б ==")
        print("  начало: " + (lines[0][:200] if lines else ""))
        for l in lines[-4:]:
            print("  " + l[:200])
        done = [l for l in lines if "loaded" in l.lower() and "model" in l.lower()]
        if done:
            print("  строка загрузки модели: " + done[-1][:220])

    has_carrier = any("piece8_ssd_coldwarm" in r or "bench_dialog.py" in r for r in rows)
    has_server = any("llama-server" in r.lower() for r in rows)
    if has_carrier:
        print("\nвердикт: носитель прогона жив - пара продолжается, второго старта не надо")
        return 0
    if has_server or port_open(PORT):
        print("\nвердикт: осиротевший сервер без носителя - он держит GPU/порт, прогонов никто не ждёт")
        return 1
    print("\nвердикт: ни носителя, ни сервера - можно стартовать заново")
    return 2


if __name__ == "__main__":
    sys.exit(main())
