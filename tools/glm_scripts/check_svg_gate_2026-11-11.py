#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Мера плана: gate() из make_kernel_progress_svg.py проходит по всем SVG на диске.

Проверяет 19 файлов docs/assets/*.svg плюс отрицательный контроль: gate обязан отказать
на XML с <!DOCTYPE> и на неэкранированной сущности. Без контроля «все прошли» ничего не значит.

Запуск: python -X utf8 check_svg_gate_2026-11-11.py
Коды: 0 все SVG прошли и контроли сработали; 1 провал меры.
"""
from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from make_kernel_progress_svg import gate  # noqa: E402

ASSETS = pathlib.Path(r"C:/Projects/Strata-3060Ti/docs/assets")


def main() -> int:
    files = sorted(ASSETS.glob("*.svg"))
    print("svg_total=%d" % len(files))
    if len(files) < 19:
        print("ПРОВАЛ: ожидалось 19 SVG, найдено %d" % len(files))
        return 1
    bad = 0
    for p in files:
        try:
            gate(p.read_text(encoding="utf-8"))
        except Exception as e:  # noqa: BLE001
            print("FAIL %s: %s" % (p.name, e))
            bad += 1
    print("svg_ok=%d svg_bad=%d" % (len(files) - bad, bad))

    controls = [("DOCTYPE", '<?xml version="1.0"?><!DOCTYPE svg><svg/>'),
                ("entity", '<svg>&nbsp;</svg>')]
    cbad = 0
    for name, text in controls:
        try:
            gate(text)
            print("ПРОВАЛ КОНТРОЛЯ %s: gate принял битый вход" % name)
            cbad += 1
        except Exception as e:  # noqa: BLE001 - отказ любой природы и есть ожидаемый исход
            print("контроль %s: отказ %s как ожидалось" % (name, type(e).__name__))
    return 0 if bad == 0 and cbad == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
