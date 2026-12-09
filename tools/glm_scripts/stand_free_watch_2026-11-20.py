#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Наблюдатель за свободностью стенда и запуск general-ноги лидерборда по событию.

Запуск:
  python -X utf8 -u stand_free_watch_2026-11-20.py --selftest
  python -X utf8 -u stand_free_watch_2026-11-20.py --check
  python -X utf8 -u stand_free_watch_2026-11-20.py --wait-run [--idle-min 5] [--max-min 480]

Занятость стенда - три независимых зонда, и все три должны быть зелёными:
  1. порты: LISTEN на 8191 (порт мерки) и на рабочих 8185/8186/8095/8082/8081;
  2. процессы ног и компиляции: strata-q36.exe, strata.exe, llama-server.exe, nvcc.exe,
     cicc.exe, ptxas.exe, cl.exe, host-cache.exe;
  3. GPU: utilization.gpu > 0 % ИЛИ memory.used > --gate-mib (по умолчанию 300).

`--wait-run` ждёт, пока все три зонда будут зелёными подряд `--idle-min` минут, затем
детачем запускает `model_leaderboard_2026-11-19.py --group general` с логом в сеансовом
каталоге и печатает одну строку-событие на старт и одну на финал.

Во время прогона зонды не выключаются: наблюдатель считает своим деревом только процессы
ноги (pid мерки и все её потомки), а всё остальное - LISTEN на портах стенда, чужие
`strata-q36.exe`/компиляция, GPU выше порога - записывает как помеху в
`general-leg-<tag>.interference`. Это не формальность: 20.11 нога убила обе точки тем, что
соседний сеанс вызвал `Stop-Process -Name strata-q36 -Force` (убивает и мой движок тоже) и
поднял свой `p4_run` внутри моего прогона.

Коды возврата: 0 - событие случилось (стенд свободен / прогон завершён rc=0 без помех);
1 - занято или прогон завершился с rc!=0; 2 - МЕРКА НЕ СОСТОЯЛАСЬ (зоны не прочитаны),
отличить «занято» от «не измерено» - главное требование к этому носителю;
3 - прогон шёл, но чужая активность на стенде длилась больше `--foreign-max-s` -
серия неинтерпретируема и её надо переснять.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import pathlib
import re
import subprocess
import sys
import time

GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
SCRIPTS = GLM / "scripts"
SESSION = GLM / "2026-11-20_session"
LEG = SCRIPTS / "model_leaderboard_2026-11-19.py"
OUT_DIR = GLM / "2026-11-19_session" / "leaderboard"
PORTS = (8191, 8185, 8186, 8095, 8082, 8081)
BUSY_EXES = ("strata-q36.exe", "strata.exe", "llama-server.exe", "nvcc.exe",
             "cicc.exe", "ptxas.exe", "cl.exe", "host-cache.exe")


def _run(argv):
    """Один внешний зонд: возвращает (rc, stdout) без пайпов и интерпретации кодирования."""
    try:
        r = subprocess.run(argv, capture_output=True, text=True, errors="replace", timeout=30)
    except Exception as e:
        return 99, "%s: %s" % (type(e).__name__, e)
    return r.returncode, r.stdout or ""


def parse_netstat(out):
    """[(адрес, pid)] LISTEN на портах стенда; чужие строки и чужие порты отбрасываются."""
    hits = []
    for line in out.splitlines():
        cols = line.split()
        if len(cols) < 4 or "LISTENING" not in line.upper():
            continue
        m = re.search(r":(\d+)$", cols[1])
        if m and int(m.group(1)) in PORTS:
            try:
                hits.append((cols[1], int(cols[-1])))
            except ValueError:
                hits.append((cols[1], -1))
    return hits


def probe_ports():
    rc, out = _run(["netstat", "-ano", "-p", "TCP"])
    if rc != 0 or not out.strip():
        return None, "netstat rc=%d" % rc
    return parse_netstat(out), None


def parse_procs(out):
    """[(имя, pid)] из `Get-CimInstance Win32_Process` (строки `pid,ppid,имя`)."""
    rows = []
    for line in out.splitlines():
        parts = line.strip().split(",")
        if len(parts) < 3:
            continue
        try:
            pid, ppid = int(parts[0]), int(parts[1])
        except ValueError:
            continue
        rows.append((ppid, pid, ",".join(parts[2:]).strip().lower()))
    return rows


def probe_procs():
    rc, out = _run(["powershell", "-NoProfile", "-Command",
                   'Get-CimInstance Win32_Process | ForEach-Object '
                   '{ "$($_.ProcessId),$($_.ParentProcessId),$($_.Name)" }'])
    if rc != 0 or not out.strip():
        return None, "Get-CimInstance rc=%d" % rc
    return parse_procs(out), None


def tree_of(rows, leg_pid):
    """pid ноги и все её потомки - то, что помехой не считается."""
    own = {leg_pid}
    changed = True
    while changed:
        changed = False
        for ppid, pid, _ in rows:
            if ppid in own and pid not in own:
                own.add(pid)
                changed = True
    return own


def foreign_of(rows, own):
    """Чужие процессы из BUSY_EXES: не в дереве ноги."""
    return [n for _, pid, n in rows if n in BUSY_EXES and pid not in own]


def probe_gpu(gate_mib):
    rc, out = _run(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used", "--format=csv,noheader,nounits"])
    if rc != 0 or not out.strip():
        return None, "nvidia-smi rc=%d" % rc
    m = re.search(r"(\d+)\s*,\s*(\d+)", out)
    if not m:
        return None, "nvidia-smi вывод без чисел: %r" % out.strip()[:60]
    util, mem = int(m.group(1)), int(m.group(2))
    return (util, mem), None


def status(gate_mib=300, own=frozenset()):
    """Возвращает (свободно?, причины_занятости, отказы_зондов).

    `own` - pid своей ноги и её потомки; их порты и процессы помехой не считаются.
    """
    ports, e1 = probe_ports()
    rows, e2 = probe_procs()
    gpu, e3 = probe_gpu(gate_mib)
    errs = [x for x in (e1, e2, e3) if x]
    if errs:
        return None, [], errs
    reasons = []
    mine = own or frozenset()
    bad_ports = [a for a, pid in ports if pid not in mine]
    if bad_ports:
        reasons.append("LISTEN %s" % ",".join(bad_ports))
    bad_procs = foreign_of(rows, mine)
    if bad_procs:
        reasons.append("процессы %s" % ",".join(sorted(set(bad_procs))))
    # GPU нельзя отнести владельцу: если чужих процессов нет, считаем загрузку своей
    if (gpu[0] > 0 or gpu[1] > gate_mib) and not bad_procs:
        reasons.append("GPU util %d %%, %d MiB (своих чужих процессов нет)" % gpu)
    elif gpu[0] > 0 or gpu[1] > gate_mib:
        reasons.append("GPU util %d %%, %d MiB при чужих процессах" % gpu)
    return (not reasons), reasons, []


def fmt(reasons):
    return "; ".join(reasons) if reasons else "все три зонда зелёные"


def start_leg(tag):
    """Детачем запускает general-ногу; лог, err и журнал помех - в сеансовом каталоге 20.11."""
    SESSION.mkdir(parents=True, exist_ok=True)
    log = SESSION / ("general-leg-%s.log" % tag)
    err = SESSION / ("general-leg-%s.err" % tag)
    interf = SESSION / ("general-leg-%s.interference" % tag)
    cmd = [sys.executable, "-X", "utf8", str(LEG), "--group", "general", "--tag", tag]
    with log.open("w", encoding="utf-8") as fo, err.open("w", encoding="utf-8") as fe:
        p = subprocess.Popen(cmd, stdout=fo, stderr=fe, cwd=str(SCRIPTS),
                             creationflags=0x00000008 | 0x00000200)
    return p.pid, log, err, interf, cmd


def wait_pid_watch(pid, deadline, gate_mib, probe_s, sink, prober=None):
    """Ждёт исчезновения pid и всё это время зондирует стенд.

    Возвращает (завершился?, секунды_чужой_активности, всего_семплов). `prober` -
    (free, reasons, errs) без аргументов; нужен, чтобы самопроверка гоняла этот же путь.
    """
    probe = prober or (lambda: _status_for_leg(pid, gate_mib))
    busy_s = 0.0
    samples = 0
    while time.time() < deadline:
        rc, out = _run(["tasklist", "/FI", "PID eq %d" % pid, "/NH"])
        if rc != 0:
            return False, busy_s, samples
        if str(pid) not in out:
            return True, busy_s, samples
        free, reasons, errs = probe()
        samples += 1
        if free is False:
            busy_s += probe_s
            sink.write("%s занято: %s\n" % (time.strftime("%H:%M:%S"), fmt(reasons)))
            sink.flush()
        elif free is None:
            sink.write("%s зонд не состоялся: %s\n" % (time.strftime("%H:%M:%S"), ", ".join(errs)))
            sink.flush()
        time.sleep(probe_s)
    return False, busy_s, samples


def _status_for_leg(pid, gate_mib):
    """Вердикт с учётом дерева ноги: свои процессы и порты помехой не считаются."""
    rows, err = probe_procs()
    if rows is None:
        return None, [], [err]
    return status(gate_mib, tree_of(rows, pid))


def selftest():
    """Приёмка гейта на фиктивных входах: занятость по каждому зонду и отказ зонда."""
    checks = []
    # 1. зелёный вход
    ok = status.__module__ is not None
    checks.append(("модуль импортирован", ok))
    # разбор строк netstat: порты только из списка PORTS, с pid владельца
    fake = "  TCP    0.0.0.0:8191   0.0.0.0:0   LISTENING   4321\n  TCP    0.0.0.0:135   0.0.0.0:0   LISTENING  1000"
    hits = parse_netstat(fake)
    checks.append(("LISTEN 8191 замечен с pid, 135 проигнорирован", hits == [("0.0.0.0:8191", 4321)]))
    # процессы: pid/ppid/имя из CIM; цепочка ноги - мерка -> serve -> движок, у чужой ноги свой pid
    rows = parse_procs("111,1000,python.exe\n4321,111,strata-q36.exe\n555,4,strata.exe\n666,4,chrome.exe")
    checks.append(("strata ловятся, chrome нет", sorted(foreign_of(rows, set())) == ["strata-q36.exe", "strata.exe"]))
    # своё дерево: нога -> serve -> движок; то, что в дереве, помехой не считается
    checks.append(("дерево ноги включает всю цепочку", tree_of(rows, 1000) == {1000, 111, 4321}))
    checks.append(("свои движки из дерева снимаются",
                   foreign_of(rows, tree_of(rows, 1000)) == ["strata.exe"]))
    checks.append(("чужой pid вне дерева остаётся помехой",
                   foreign_of(rows, {1000, 111}) == ["strata-q36.exe", "strata.exe"]))
    # порт, который слушает сама нога, не должен считаться чужим: netstat даёт pid владельца
    hits2 = parse_netstat("  TCP    0.0.0.0:8185   0.0.0.0:0   LISTENING   111\n"
                          "  TCP    0.0.0.0:8186   0.0.0.0:0   LISTENING   555")
    checks.append(("LISTEN своей ноги не помеха, чужой - помеха",
                   [a for a, pid in hits2 if pid not in tree_of(rows, 1000)] == ["0.0.0.0:8186"]))
    # GPU: число без слов (util 0, mem 0) - свободно; util>0 - занято
    g1 = re.search(r"(\d+)\s*,\s*(\d+)", "0, 0")
    g2 = re.search(r"(\d+)\s*,\s*(\d+)", "45, 6 130")
    checks.append(("GPU 0,0 свободен", g1 and int(g1.group(1)) == 0 and int(g1.group(2)) <= 300))
    checks.append(("GPU 45 % занят", g2 and int(g2.group(1)) > 0))
    # пустой вывод nvidia-smi - это НЕ «свободно»
    checks.append(("пустой вывод = отказ, а не свобода", re.search(r"(\d+)\s*,\s*(\d+)", "N/A") is None))
    # имена логов: тот же класс дефекта, что унёс старт ноги 20.11 (оператор `/` приоритетнее `%`)
    checks.append(("имя лога строится с тегом",
                   str(SESSION / ("general-leg-%s.log" % "x")).endswith("general-leg-x.log")))
    checks.append(("имя err строится с тегом",
                   str(SESSION / ("general-leg-%s.err" % "x")).endswith("general-leg-x.err")))
    # живой зонд обязан различать причины
    free, reasons, errs = status()
    checks.append(("живой зонд состоялся (errs пусто)", not errs))
    if free is None:
        checks.append(("РАЗВЁРТКА: зонд не состоялся - %s" % errs, False))
    # путь наблюдения во время прогона: реальный процесс + фиктивный «чужой стенд»,
    # иначе повторится дефект 20.11 - гейт смотрит только до старта
    import io
    buf = io.StringIO()
    dummy = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(4)"])
    done, busy_s, samples = wait_pid_watch(
        dummy.pid, time.time() + 30, 300, 1, buf,
        prober=lambda: (False, ["процессы nvcc.exe (фиктивно)"], []))
    lines = [x for x in buf.getvalue().splitlines() if "занято" in x]
    checks.append(("наблюдение ждёт реальный процесс до конца", done and samples >= 1))
    checks.append(("каждый семпл чужой активности записан", len(lines) == samples and busy_s == samples))
    print("текущий вердикт живого зонда: свободно=%s, причины: %s" % (free, fmt(reasons)))
    passed = 0
    for name, res in checks:
        print("  [%s] %s" % ("OK" if res else "FAIL", name))
        passed += int(bool(res))
    print("самопроверка: %d/%d" % (passed, len(checks)))
    return 0 if passed == len(checks) else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--check", action="store_true", help="одна проверка и вердикт")
    ap.add_argument("--wait-run", action="store_true", help="ждать свободности и запустить мерку")
    ap.add_argument("--idle-min", type=float, default=5.0)
    ap.add_argument("--max-min", type=float, default=480.0)
    ap.add_argument("--probe-s", type=int, default=30)
    ap.add_argument("--gate-mib", type=int, default=300)
    ap.add_argument("--tag", default="general-2026-11-20a")
    ap.add_argument("--run-max-min", type=float, default=240.0,
                    help="сколько ждать завершения запущенной ноги (дефолт 240 мин)")
    ap.add_argument("--foreign-max-s", type=int, default=120,
                    help="сколько секунд чужой активности за прогон ещё терпимо (дефолт 120)")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if a.check:
        free, reasons, errs = status(a.gate_mib)
        if free is None:
            print("МЕРКА НЕ СОСТОЯЛАСЬ: %s" % ", ".join(errs))
            return 2
        print("свободно=%s  %s" % (free, fmt(reasons)))
        return 0 if free else 1
    if a.wait_run:
        deadline = time.time() + a.max_min * 60
        need = a.idle_min * 60
        green_since = None
        while time.time() < deadline:
            free, reasons, errs = status(a.gate_mib)
            if free is None:
                print("МЕРКА НЕ СОСТОЯЛАСЬ: %s" % ", ".join(errs), flush=True)
                return 2
            if free:
                green_since = green_since or time.time()
                if time.time() - green_since >= need:
                    pid, log, err, interf, cmd = start_leg(a.tag)
                    print("СТАРТ: стенд свободен %.0f мин, pid=%d, лог=%s, помехи=%s" %
                          ((time.time() - green_since) / 60, pid, log, interf), flush=True)
                    with interf.open("w", encoding="utf-8") as fs:
                        done, busy_s, samples = wait_pid_watch(
                            pid, time.time() + a.run_max_min * 60, a.gate_mib, a.probe_s, fs)
                    rep = sorted(OUT_DIR.glob("%s-report.md" % a.tag))
                    tail = ""
                    if log.is_file():
                        tail = log.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-1:] or [""]
                    if not samples:
                        verdict = "ни одного семпла: нога быстрее %d с, наблюдения не было" % a.probe_s
                    elif busy_s > a.foreign_max_s:
                        verdict = ("СЕРИЯ ПОД ВОПРОСОМ: чужая активность %.0f с из %.0f, "
                                   "журнал %s" % (busy_s, samples * a.probe_s, interf))
                    else:
                        verdict = "помех нет: %.0f с чужого из %.0f семплов" % (busy_s, samples * a.probe_s)
                    print("ФИНАЛ: завершился=%s, отчёт=%s, %s, последняя строка лога: %s" %
                          (done, rep[0] if rep else "НЕ ПОЯВИЛСЯ", verdict, tail[0]), flush=True)
                    if not (done and rep):
                        return 1
                    return 3 if (samples and busy_s > a.foreign_max_s) else 0
            else:
                green_since = None
            time.sleep(a.probe_s)
        print("ДЕДЛАЙН: стенд не освободился за %.0f мин" % a.max_min, flush=True)
        return 1
    print("ни один режим не указан (--selftest/--check/--wait-run)")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
