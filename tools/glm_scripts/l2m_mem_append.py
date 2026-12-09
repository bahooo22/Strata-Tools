#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Байтовый append блока в файл памяти с гейтами (A, 03.12).

Нужен, чтобы дописка своего блока не затирала чужие: файл памяти пишут несколько
сеансов, и Edit по устаревшему снимку стер бы чужую работу. Гейты:
  --gate ПОДСТРОКА  - отсутствие подстройки = чужой блок пропал, дописку не делать;
  идемпотентность   - первая строка блока уже в файле = второй раз не дописываем;
  --bak ФАЙЛ        - страховка обязательно создана до записи.

Запуск: python -X utf8 l2m_mem_append.py БЛОК.md [--target ФАЙЛ] [--gate СТРОКА] [--bak ФАЙЛ]
"""
from __future__ import annotations

import argparse
import hashlib
import pathlib
import shutil
import sys

sys.stdout.reconfigure(encoding='utf-8')

ЦЕЛЬ = (r'C:/Users/eXample/.qoder/projects/'
        'E--eXample-Documents-Source-Github-Strata-3060Ti/memory/project-strata-log2md-converter.md')


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('block')
    ap.add_argument('--target', default=ЦЕЛЬ)
    ap.add_argument('--gate', default='')
    ap.add_argument('--bak', default='')
    a = ap.parse_args(argv)

    tgt = pathlib.Path(a.target)
    blk = pathlib.Path(a.block)
    if not tgt.is_file() or not blk.is_file():
        print('ПРОВАЛ МЕРЫ: вход нечитаем')
        return 2
    before = tgt.read_bytes()
    body = blk.read_bytes()
    head = body.replace(b'\r\n', b'\n').split(b'\n')[0]
    if a.gate and a.gate.encode('utf-8') not in before:
        print('ГЕЙТ: чужой блок пропал - дописку не делаю')
        return 1
    if head and head in before:
        print('ГЕЙТ: блок уже дописан - второй раз не дописываем')
        return 1
    if a.bak:
        shutil.copy2(tgt, a.bak)
        print('страховка:', a.bak, '/ sha', hashlib.sha256(before).hexdigest()[:12])
    else:
        print('ГЕЙТ: без --bak не дописываю')
        return 2
    body = body.replace(b'\n', b'\r\n').replace(b'\r\r\n', b'\r\n')
    if not body.endswith(b'\r\n'):
        body += b'\r\n'
    pre = b'' if before.endswith(b'\n') else b'\r\n'
    out = before + pre + b'\r\n' + body
    tgt.write_bytes(out)
    print('байт', len(before), '->', len(out), '| строк', len(out.splitlines()),
          '| CR', out.count(b'\r'), '| sha', hashlib.sha256(out).hexdigest()[:12])
    print('чужой блок на месте:', bool(a.gate) and a.gate.encode('utf-8') in out)
    print('мой блок на месте:', head in out)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
