#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Идентичность exe носителя замера: путь, размер, mtime, sha256 - против времени записей журнала.

Зачем: поле build в JSONL - ИМЯ КАТАЛОГА, а не содержимое. Если каталог перезаписывали
между съёмками, две записи с одинаковым build сняты разными бинарями, и любое сравнение
по ним ложно. Мера отвечает на вопрос «мог ли exe измениться между двумя записями»
по mtime файла и его хешу.

rc: 0 - файл не менялся между записями (mtime раньше обеих); 1 - менялся (сравнение невалидно);
    3 - exe или журнал не найдены.
"""
from __future__ import annotations
import argparse
import datetime as dt
import hashlib
import json
import pathlib
import sys

CAR = {"strata": "strata-q36.exe", "llama": "llama-server.exe"}


def stamp_to_dt(s: str) -> dt.datetime:
    return dt.datetime.strptime(s, "%Y-%m-%dT%H:%M:%S")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=r"C:\Projects\Strata-3060Ti\engine", help="каталог носителя сборки")
    ap.add_argument("--stamps", nargs="*", default=["2026-11-17T10:57:12", "2026-11-18T20:11:54"],
                    help="времени записей журнала, между которыми проверяется неизменность")
    ap.add_argument("--dirs", nargs="*", default=["sync1636-build-strata", "build-head-1811"])
    ap.add_argument("--sha", action="store_true", help="считать sha256 (медленно, 30+ МиБ на файл)")
    args = ap.parse_args()

    root = pathlib.Path(args.root)
    if not root.is_dir():
        print(f"ОТКАЗ: носителя нет: {root}")
        return 3

    rc = 0
    for d in args.dirs:
        p = root / d
        if not p.is_dir():
            print(f"ОТКАЗ: каталога нет: {p}")
            return 3
        found = [x for name in CAR.values() for x in [p / name] if x.is_file()] or \
                [x for x in p.rglob("*.exe")]
        print(f"\n=== {d} ===")
        if not found:
            print(f"  ни одного .exe в {p}")
            rc = 1
            continue
        for f in sorted(found)[:6]:
            st = f.stat()
            m = dt.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S")
            line = f"  {f.relative_to(p)}  {st.st_size:,} Б  mtime={m}"
            if args.sha:
                h = hashlib.sha256(f.read_bytes()).hexdigest()[:16]
                line += f"  sha256[:16]={h}"
            print(line)
            for s in args.stamps:
                dts = stamp_to_dt(s)
                same = "НЕ менялся" if st.st_mtime < dts.timestamp() else "ИЗМЕНЁН ПОСЛЕ"
                if st.st_mtime >= dts.timestamp():
                    rc = max(rc, 1)
                print(f"      относительно записи {s}: {same}")
    print("\nвердикт:", "бинарь между записями не менялся" if rc == 0 else
          ("exe менялся между записями - сравнение по полю build невалидно" if rc == 1 else "мера не состоялась"))
    return rc


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
