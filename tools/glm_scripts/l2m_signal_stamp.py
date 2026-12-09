#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Замер времени прибытия письма/сигнала в моём журнале сеанса.

Печатает номер строки, поле timestamp и роль записи, где впервые встретился игла
(Turn ID или фрагмент письма), и задержку канала относительно указанного времени
рождения (поле завершение времени у сигнала или время письма у автора).
Локальный mtime для этого не использовать: он в часах хоста (UTC+3).

Запуск: python -X utf8 l2m_signal_stamp.py ИГЛА [РОЖДЕНИЕ_ISO] [ЖУРНАЛ]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib

КАТАЛОГ = pathlib.Path(r'C:/Users/eXample/.qoder/projects/E--eXample-Documents-Source-Github-Strata-3060Ti')


def parse_iso(s: str) -> dt.datetime | None:
    if not s:
        return None
    txt = s.strip().replace('Z', '+00:00')
    try:
        d = dt.datetime.fromisoformat(txt)
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('needle')
    ap.add_argument('born', nargs='?', default='')
    ap.add_argument('journal', nargs='?', default='443fddf1-c6a1-4de1-a762-0b61e5ca941c.jsonl')
    a = ap.parse_args(argv)
    p = pathlib.Path(a.journal)
    if not p.is_absolute():
        p = КАТАЛОГ / p
    if not p.is_file():
        print('ПРОВАЛ МЕРЫ: журнал нечитаем:', p)
        return 2
    hits = 0
    with p.open('r', encoding='utf-8', errors='replace') as fh:
        for lineno, line in enumerate(fh, 1):
            if a.needle not in line:
                continue
            hits += 1
            try:
                d = json.loads(line)
            except Exception:
                print(lineno, 'строка не распарсилась')
                continue
            role = (d.get('message', {}) or {}).get('role') or d.get('type')
            ts = d.get('timestamp')
            print('hit', hits, '| строка', lineno, '| timestamp', ts, '| роль', role)
            born = parse_iso(a.born)
            got = parse_iso(str(ts or ''))
            if born and got:
                delta = got - born
                print('задержка канала:', str(delta).split('.')[0])
            if hits >= 3:
                break
    if not hits:
        print('ПРОВАЛ МЕРЫ: игла не найдена')
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
