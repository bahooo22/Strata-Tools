#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Часы, мощность и утилизация GPU ВО ВРЕМЯ точки, плюс сводка по фазам из той же записи.

Зачем: pp упала с 1347,0 до ~1050 при неизменном exe, неизменном носителе и одинаковых
argv. Единственный оставшийся класс причин - электрический (часы, мощность, тепло), его нельзя
вывести из журнала: надо смотреть SM/MEM clock и draw одновременно с прогоном. Точка
снимается штатным носителем, чтобы запись журнала и сэмпли совпали по времени.

Свод печатает: медиану и максимум SM-часов, медиану MEM-часов, максимум мощности и
температуры, долю сэмплов с util > 50 %, и рядом pp/tg из добавленной записи.

С 18.11 эта же мерка - штатный съёмщик точек r3 (кусок 4): --build-dir выбирает носитель
сборки, --extra пробрасывает в носитель tune-аргументы, --fa задаёт эффективный attention.
Часовой штамп обязателен в паре pin/v2: междневный сдвиг tg на том же exe оказался следствием
pstate, поэтому без часов точка дня не сопоставима с точкой другого дня.

rc: 0 - прогон и сэмпли состоялись; 1 - запись не появилась или сэмпли пусты;
    2 - носитель вернул ненулевой rc (свод и запись печатаются до кода возврата).
"""
from __future__ import annotations
import argparse
import datetime as dt
import json
import os
import pathlib
import statistics
import subprocess
import sys
import time

GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
SCRIPTS = GLM / "scripts"
RUNNER = SCRIPTS / "grid16_run_2026-11-16.py"
Q = "timestamp,pstate,clocks.sm,clocks.mem,power.draw,temperature.gpu,utilization.gpu,utilization.memory,clocks_event_reasons.active"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--family", default="kat-iq4xs")
    ap.add_argument("--window", default="64k")
    ap.add_argument("--tag", default="clock-probe")
    ap.add_argument("--journal", default=str(GLM / "2026-11-18_session" / "grid16-2026-11-18.jsonl"))
    ap.add_argument("--build-dir", default="",
                    help="каталог exe strata-ноги (env STRATA_BUILD_DIR); пусто - носитель из build-dir.txt")
    ap.add_argument("--fa", default="-1",
                    help="значение STRATA_Q36_FA_LAYER: -1 = выключен (и пин, и новые exe читают как cuBLAS), "
                         "all = FA на всех слоях, default = не передавать флаг вовсе")
    ap.add_argument("--extra", action="append", default=[],
                    help="дополнительный аргумент носителя, повторяемый; форма ТОЛЬКО с «=» "
                         "(--extra=--tune --extra=--tune-combos=256|8), пробельную argparse отвергает")
    args = ap.parse_args()

    journal = pathlib.Path(args.journal)
    # смещение хвоста берём в БАЙТАХ (st_size) и читаем бинарно: текстовый срез [before:]
    # режет по символам и на многобайтовой кириллице разрывает строку посередине
    before = journal.stat().st_size if journal.is_file() else 0
    samples = GLM / "2026-11-18_session" / f"clocks-{args.tag}.csv"

    # в pipe nvidia-smi буферизует и теряет хвост при terminate (прогон 155 с дал лишь 45
    # строк, все - с часов простоя) - писать сразу в файл
    sf = open(samples, "w", encoding="utf-8", errors="replace")
    proc = subprocess.Popen(["nvidia-smi", f"--query-gpu={Q}", "--format=csv,noheader", "-l", "1"],
                            stdout=sf, stderr=subprocess.STDOUT, text=True)
    # Значение --fa обязано быть одинаковым на обеих ногах пары. Пин sync1622 env не читает
    # вообще, а новая голова читает: в r1/r2 это дало cuBLAS против FA-all на одной argv.
    # "-1" - штатный дефолт движка, то есть на обеих ногах attention одинаково выключен.
    child_env = {**os.environ, "STRATA_Q36_FA_LAYER": args.fa}
    if args.build_dir:
        child_env["STRATA_BUILD_DIR"] = args.build_dir
    cmd = [sys.executable, "-u", str(RUNNER), "--run", args.family,
           "--legs", "strata", "--windows", args.window, "--tag", args.tag] + list(args.extra)
    try:
        run = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                             timeout=1800, env=child_env)
    finally:
        time.sleep(2)
        proc.terminate()
        sf.close()

    if run.returncode:
        # Печатать сразу: ниже возможны ранние выходы rc=1 (нет сэмплов / нет записи),
        # а доказательство - argv и вердикт носителя - живёт в его stdout.
        # Для r3 rc=2 у носителя = «tg ниже MIN_TG», запись в журнале при этом есть.
        print(f"ВНИМАНИЕ: носитель вернул rc={run.returncode}")
        print((run.stdout or "")[-1200:])
        if run.stderr:
            print("stderr:", run.stderr[-400:])

    out = samples.read_text(encoding="utf-8", errors="replace")

    sm, mem, pw, tp, util, reasons = [], [], [], [], [], {}
    pstate = {}
    for line in out.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 9:
            continue
        try:
            pstate[parts[1]] = pstate.get(parts[1], 0) + 1
            sm.append(float(parts[2].split()[0]))
            mem.append(float(parts[3].split()[0]))
            pw.append(float(parts[4].split()[0]))
            tp.append(float(parts[5].split()[0]))
            util.append(float(parts[6].split()[0]))
        except (ValueError, IndexError):
            continue
        reasons[parts[8]] = reasons.get(parts[8], 0) + 1
    if not sm:
        print("ОТКАЗ: nvidia-smi не дал сэмплов")
        return 1

    print(f"сэмплов: {len(sm)} (по 1 с)")
    print("pstate за прогон:", ", ".join(f"{k} ({v} с)" for k, v in sorted(
        pstate.items(), key=lambda kv: -kv[1])))
    print(f"SM clock:     медиана {statistics.median(sm):.0f} МГц, максимум {max(sm):.0f}, "
          f"95-й {sorted(sm)[int(len(sm) * 0.95) - 1]:.0f}")
    print(f"MEM clock:    медиана {statistics.median(mem):.0f} МГц, максимум {max(mem):.0f}")
    print(f"Power:        медиана {statistics.median(pw):.1f} Вт, максимум {max(pw):.1f} Вт")
    print(f"Температура:  медиана {statistics.median(tp):.1f} C, максимум {max(tp):.1f} C")
    print(f"GPU util:     медиана {statistics.median(util):.0f} %, доля сэмплов > 50 %: "
          f"{sum(1 for u in util if u > 50) / len(util) * 100:.0f} %")
    if len(sm) < 100:
        print(f"ВНИМАНИЕ: сэмплов {len(sm)}, а прогон длится ~155 с - покрытие неполное, "
              f"вывод о часах считать нельзя")
    print("причины ограничений часов:", ", ".join(f"{k} ({v} с)" for k, v in sorted(
        reasons.items(), key=lambda kv: -kv[1])[:5]))

    with open(journal, "rb") as fh:
        fh.seek(before)
        new = fh.read().decode("utf-8", errors="replace")
    rec = None
    for line in new.splitlines():
        if line.strip():
            rec = json.loads(line)
    if not rec:
        print("ОТКАЗ: записи в журнале нет")
        return 1
    print(f"\nзапись: {rec.get('stamp')} {rec.get('family')} {rec.get('window')} tag={rec.get('tag')} "
          f"build={rec.get('build')} pp={rec.get('pp')} tg={rec.get('tg')} "
          f"read={rec.get('prefill_ms')} gen={rec.get('gen_ms')} knobs={rec.get('knobs')}")
    return 2 if run.returncode else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
