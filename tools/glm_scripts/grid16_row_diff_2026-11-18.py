#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Разбор одного и того же окна по всем полям журнала + состояние VRAM стенда.

Зачем: точка fa-off на том же exe, что и база 16/17.11, дала pp -22 % и tg -29 %.
Прежде чем объяснять это кодом, надо исключить состояние среды - сравнить ВСЕ поля
записей (носитель менялся сегодня трижды) и посмотреть, кто держит видеопамять.

rc: 0 - записи сопоставимы по входам; 1 - вход разный (мера нерелевантна);
    3 - нужной записи в журнале нет.
"""
from __future__ import annotations
import argparse
import io
import json
import pathlib
import subprocess
import sys

GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
DAYS = [GLM / "2026-11-16_session" / "grid16-2026-11-16.jsonl",
        GLM / "2026-11-17_session" / "grid16-2026-11-17.jsonl",
        GLM / "2026-11-18_session" / "grid16-2026-11-18.jsonl"]
WANT = [("2026-11-16", None), ("2026-11-17", "repeat"), ("2026-11-18", "head-rerun"), ("2026-11-18", "fa-off")]
FIELDS = ["stamp", "leg", "build", "tag", "engine", "super", "att_mb", "reserve_mib", "chars", "master_len",
          "model_path", "ctx", "port", "pp", "tg", "prefill", "knobs", "note", "markers", "rc", "seconds"]


def pick(path: pathlib.Path, day: str, tag):
    for line in io.open(path, encoding="utf-8", errors="replace"):
        if not line.strip():
            continue
        r = json.loads(line)
        if r.get("family") != "kat-iq4xs" or r.get("window") != "64k":
            continue
        if r.get("leg") != "strata" or str(r.get("super")) != "8" or str(r.get("att_mb")) != "256" \
                or str(r.get("reserve_mib")) != "512":
            continue
        if not r.get("stamp", "").startswith(day):
            continue
        if tag is None and r.get("tag") in (None, "") and r.get("pp"):
            yield r
        elif tag is not None and r.get("tag") == tag:
            yield r


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--full", action="store_true", help="печатать ВСЕ ключи записей, а не только FIELDS")
    args = ap.parse_args()

    rows = []
    for day, tag in WANT:
        for p in DAYS:
            if not p.parent.name.startswith(day):
                continue
            got = list(pick(p, day, tag))
            if not got:
                print(f"НЕТ ЗАПИСИ: {day} tag={tag} в {p.parent.name}")
                return 3
            rows.append(got[-1])

    header = ["поле"] + [f'{r["stamp"][5:16].replace("T", " ")} {r.get("tag") or "base"}' for r in rows]
    cols = [len(h) for h in header]
    body = []
    for f in FIELDS:
        vals = []
        for r in rows:
            v = r.get(f)
            if isinstance(v, (list, dict)):
                v = json.dumps(v, ensure_ascii=False)
            vals.append("-" if v is None else str(v))
        body.append([f] + vals)
    for row in body:
        cols = [max(c, min(len(x), 46)) for c, x in zip(cols, row)]
    def line(row):
        return "  ".join(x[:46].ljust(c) for x, c in zip(row, cols))
    print(line(header))
    print(line(["-" * c for c in cols]))
    for row in body:
        print(line(row))

    if args.full:
        keys = sorted({k for r in rows for k in r})
        print("=== поключевое различие (строка 2 = база 17.11, строка 4 = fa-off 18.11, exe один) ===")
        for k in keys:
            vals = [json.dumps(r.get(k), ensure_ascii=False) if isinstance(r.get(k), (list, dict))
                    else str(r.get(k)) for r in rows]
            # метка сравнивает ТОЛЬКО показываемую пару (база 17.11 и fa-off), иначе поле
            # светилось бы различием из-за колонок head, где значения и так равны
            mark = "" if vals[1] == vals[3] else "   <== РАЗЛИЧИЕ"
            print(f'  {k}: {vals[1]}  |  {vals[3]}{mark}')
        return 0

    same = all(r.get("chars") == rows[0].get("chars") and r.get("model_path") == rows[0].get("model_path")
               and r.get("super") == rows[0].get("super") and r.get("att_mb") == rows[0].get("att_mb")
               and r.get("reserve_mib") == rows[0].get("reserve_mib") for r in rows)
    print(f"\nвходы (chars/model/super/att/reserve) одинаковы: {same}")

    print("\n=== баннер движка целиком ===")
    for r in rows:
        print(f'[{r["stamp"]} {r.get("tag") or "base"}] {r.get("engine")}')

    print("\n=== nvidia-smi ===")
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.used,memory.total,utilization.gpu,"
                              "temperature.gpu,clocks.sm,clocks.max.sm,power.draw",
                              "--format=csv,noheader"], capture_output=True, text=True, timeout=60)
        print(out.stdout.strip() or out.stderr.strip())
        procs = subprocess.run(["nvidia-smi", "--query-compute-apps=pid,process_name,used_memory",
                                "--format=csv,noheader"], capture_output=True, text=True, timeout=60)
        print("процессы на GPU:")
        print(procs.stdout.strip() or "(нет compute-процессов)")
    except Exception as e:
        print(f"nvidia-smi недоступен: {e}")
    return 0 if same else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
