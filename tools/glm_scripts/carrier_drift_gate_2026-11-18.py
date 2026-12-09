#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Что в носителе сборки изменилось после времени записи журнала.

Поле build в JSONL - имя каталога, а каталог живёт между съёмками: exe мог не трогаться,
тогда как его зависимости (ggml-cuda.dll, cublas, cudart) - перезаписаны. Мера печатает
ВСЕ файлы дерева с mtime позже указанной метки, с группировкой по расширению; так видно,
одной подменой DLL объясняется расхождение или нет.

rc: 0 - после метки ничего не менялось; 1 - есть изменённые файлы (список); 3 - дерева нет.
"""
from __future__ import annotations
import argparse
import collections
import datetime as dt
import pathlib
import sys

EXT_MARK = {".dll": "зависимость", ".exe": "движок", ".cu": "код", ".json": "профиль"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("dirs", nargs="+", help="каталоги-носители (F:\\tmp\\sync1636-build-strata ..)")
    ap.add_argument("--since", default="2026-11-17 10:57:12", help="метка записи журнала, локальное время")
    ap.add_argument("--show", type=int, default=25)
    args = ap.parse_args()

    since = dt.datetime.strptime(args.since, "%Y-%m-%d %H:%M:%S").timestamp()
    rc = 0
    for d in args.dirs:
        p = pathlib.Path(d)
        if not p.is_dir():
            print(f"ОТКАЗ: дерева нет: {p}")
            return 3
        files = [x for x in p.rglob("*") if x.is_file()]
        new = [x for x in files if x.stat().st_mtime > since]
        print(f"\n=== {p.name}: файлов {len(files)}, изменено после {args.since}: {len(new)}")
        by_ext = collections.Counter(x.suffix.lower() for x in new)
        for ext, n in by_ext.most_common():
            print(f"   {ext or '(без расширения)':<12} {n:>4}  {EXT_MARK.get(ext.lower(), '')}")
        for x in sorted(new, key=lambda y: y.stat().st_mtime)[: args.show]:
            m = dt.datetime.fromtimestamp(x.stat().st_mtime).strftime("%m-%d %H:%M:%S")
            print(f"   {m}  {x.stat().st_size:>14,} Б  {x.relative_to(p)}")
        if len(new) > args.show:
            print(f"   ... ещё {len(new) - args.show}")
        if new:
            rc = 1
    print("\nвердикт:", "носитель после записи не менялся - обе съёмки на одном содержимом"
          if rc == 0 else "содержимое носителя менялось между съёмками")
    return rc


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
