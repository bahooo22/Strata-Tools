#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""piece26_pair_abort: остановить нерабочую пару `ssd-cw` и сохранить доказательства.

Замер 18.11 07:29 по первичнику (`E:/tmp/dialog-llama.log`, 45 строк):
- `common_fit_params: failed to fit params to free device memory: n_gpu_layers already set by user
  to 99, abort` - heretic-Q5_K_M (23,06 ГиБ) при `-ngl 99` не влезает в 8 ГиБ VRAM;
- скорость промпта монотонно падает 53,95 -> 32,78 ток/с (рабочий профиль llama 96k по памяти
  стенда - ncmoe 30 / ub 8192, pp ~866-900), за 33 минуты снято 0,70 одного заполнения из двух
  прогонов пары - то есть пара стоит ~3 часа GPU и отвечает не на холодный/тёплый кэш, а на
  переполнение VRAM;
- `exe` носителя - `engine/third_party/llama.cpp/build/bin/llama-server.exe`, загрузчик 10 240 Б
  от 29.10 03:14 из gitignored-дерева, тогда как `llama_commit` в той же строке считается от
  `ROOT/llama.cpp` (2ba6f5c83) - поле не описывает измеряемый бинарник.

Скрипт: (1) копирует серверный лог и stderr пары в артефакты ДО остановки (следующий прогон
затрёт `dialog-llama.log`, `bench_dialog.py:122` открывает его на запись); (2) снимает дерево
процессов прогона; (3) гасит дерево; (4) проверяет, что порт 8898 свободен и ни одной метки не
осталось; (5) ищет все `llama-server.exe` стенда с временем сборки - чем мерить правильную ногу.

Коды: 0 - остановлено и доказано, 1 - остались живые процессы прогона, 2 - проверка не состоялась.
"""
import datetime
import json
import os
import shutil
import socket
import subprocess
import sys
import time

ROOT = r"C:\Projects\Strata-3060Ti"
TMP = r"E:\tmp"
ART = r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-18_session"
LABELS = ("piece8_ssd_coldwarm", "bench_dialog.py", "piece27_fit_probe")
PORT = 8898


def sh(args):
    p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def hm(ts):
    return datetime.datetime.fromtimestamp(ts).strftime("%d.%m %H:%M:%S")


def processes():
    """Строки (pid, ppid, name, cmdline) через CIM.

    Прежняя попытка разбирать `wmic /FORMAT:CSV` своей копией провалилась: wmic отдаёт UTF-16,
    ключи DictReader не собираются, PID вышли пустыми и `taskkill` получил пустой аргумент
    (находка 18.11 07:30). CIM+JSON не зависит ни от кодировки, ни от порядка колонок.
    """
    ps = ("Get-CimInstance Win32_Process -Filter \"Name='python.exe' OR Name='pythonw.exe' OR "
          "Name='llama-server.exe' OR Name='strata-q36.exe'\" | Where-Object { $_.CommandLine -match "
          "'piece8_ssd_coldwarm|bench_dialog.py|piece27_fit_probe' -or $_.Name -eq 'llama-server.exe' } | "
          "Select-Object ProcessId,ParentProcessId,Name,CommandLine | ConvertTo-Json -Compress")
    rc, out = sh(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps])
    if rc:
        print("  ПРОВЕРКА НЕ СОСТОЯЛАСЬ: CIM rc=%d %s" % (rc, out.strip()[:160]))
        return None
    text = out.strip()
    if not text:
        return []
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        print("  ПРОВЕРКА НЕ СОСТОЯЛАСЬ: JSON CIM не разобран (%s), первые 160 Б: %s" % (e, text[:160]))
        return None
    if isinstance(data, dict):
        data = [data]
    return [(str(r.get("ProcessId") or ""), str(r.get("ParentProcessId") or ""),
             (r.get("Name") or "").strip(), (r.get("CommandLine") or "").strip()) for r in data]



def main():
    skip_ev = "--no-evidence" in sys.argv[1:]
    print("== 1. Доказательства до остановки ==")
    stamp = datetime.datetime.now().strftime("%H%M")
    if not os.path.isdir(ART):
        print("  ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет каталога артефактов %s" % ART)
        return 2
    pairs = () if skip_ev else (
        ("dialog-llama.log", "abort%s-llama-server.log" % stamp),
        ("ssd-cw-1.err.txt", "abort%s-ssd-cw-1.err.txt" % stamp),
        ("ssd-cw-1.jsonl", "abort%s-ssd-cw-1.jsonl" % stamp))
    if skip_ev:
        print("  пропущено по --no-evidence: повторный контроль, а не первая остановка")
    for src_name, dst_name in pairs:
        src = os.path.join(TMP, src_name)
        dst = os.path.join(ART, dst_name)
        if os.path.isfile(src):
            shutil.copy2(src, dst)
            print("  %s -> %s (%d Б)" % (src_name, dst, os.path.getsize(dst)))
        else:
            print("  %s: НЕТ (не скопировано)" % src_name)

    print()
    print("== 2. Дерево прогона ==")
    procs = processes()
    if not procs:
        print("  ПРОВЕРКА НЕ СОСТОЯЛАСЬ: список процессов пуст (или никого нет - тогда остановка не нужна)")
        return 2
    hits = [p for p in procs if any(l in p[3] for l in LABELS) or p[2].lower() == "llama-server.exe"]
    parents = [p for p in hits if any(l in p[3] for l in LABELS)]
    for pid, ppid, name, cl in hits:
        print("  pid=%-7s ppid=%-7s %-22s %s" % (pid, ppid, name, cl[:120]))
    if not parents:
        orphans = [p for p in hits if p[2].lower() == "llama-server.exe"]
        if not orphans:
            print("  ни раннера, ни сервера - остановки не требуется")
            return 0
        print("  раннера нет, но осиротевший сервер жив (%s) - снимаем его"
              % ",".join(p[0] for p in orphans))
        parents = orphans

    print()
    print("== 3. Остановка деревьев ==")
    killed = []
    for pid, ppid, name, cl in parents:
        rc, out = sh(["taskkill", "/T", "/F", "/PID", pid])
        print("  taskkill /T /F /PID %s -> rc=%d %s" % (pid, rc, out.strip()[:160]))
        killed.append(pid)
    time.sleep(6.0)

    print()
    print("== 4. Контроль ==")
    procs2 = processes()
    if procs2 is None:
        return 2
    left = [p for p in procs2 if any(l in p[3] for l in LABELS) or p[2].lower() == "llama-server.exe"]
    for pid, ppid, name, cl in left:
        print("  ЖИВОЙ: pid=%-7s ppid=%-7s %-22s %s" % (pid, ppid, name, cl[:120]))
    if left:
        print("  добиваю одиночные процессы (дерево через /T не снялось)")
        for pid, ppid, name, cl in left:
            if pid.isdigit():
                rc9, out9 = sh(["taskkill", "/F", "/PID", pid])
                print("    taskkill /F /PID %s (%s) -> rc=%d %s" % (pid, name, rc9, out9.strip()[:120]))
        time.sleep(5.0)
        procs3 = processes()
        if procs3 is None:
            return 2
        left = [p for p in procs3 if any(l in p[3] for l in LABELS) or p[2].lower() == "llama-server.exe"]
        for pid, ppid, name, cl in left:
            print("  ПОСЛЕ ДОБИВКИ ЖИВОЙ: pid=%-7s %-22s %s" % (pid, name, cl[:120]))
    if not left:
        print("  процессов прогона нет")
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(2)
    busy = s.connect_ex(("127.0.0.1", PORT)) == 0
    s.close()
    print("  порт %d: %s" % (PORT, "ЗАНЯТ" if busy else "свободен"))
    for name in os.listdir(TMP):
        if name.startswith("ssd-cw"):
            p = os.path.join(TMP, name)
            print("  носитель %s: %d Б, %s" % (name, os.path.getsize(p), hm(os.path.getmtime(p))))
    print("  строки в ssd-cw-1.jsonl: %d"
          % len(open(os.path.join(TMP, "ssd-cw-1.jsonl"), encoding="utf-8",
                     errors="replace").read().splitlines())
          if os.path.isfile(os.path.join(TMP, "ssd-cw-1.jsonl")) else "  ssd-cw-1.jsonl: нет файла")

    print()
    print("== 5. Все llama-server.exe стенда (чем мерить легальную ногу) ==")
    found = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        depth = os.path.relpath(dirpath, ROOT).count(os.sep)
        if depth > 4:
            dirnames[:] = []
            continue
        for f in filenames:
            if f.lower() == "llama-server.exe":
                p = os.path.join(dirpath, f)
                try:
                    st = os.stat(p)
                except OSError:
                    continue
                found.append((st.st_mtime, p, st.st_size))
    for ts, p, size in sorted(found, reverse=True):
        rel = os.path.relpath(p, ROOT)
        print("  %s  %12d Б  %s" % (hm(ts), size, rel))
    print("  всего носителей llama-server.exe: %d" % len(found))

    if left or busy:
        print("\nИТОГ: прогон не остановлен полностью - находки выше")
        return 1
    print("\nИТОГ: пара остановлена, доказательства в %s" % ART)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
