#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Мерка §2.7: где каждое число двух диаграмм реально лежит в первичнике.

Подписи опубликованных SVG и docstring модуля ссылаются на диапазоны строк profiles.md. Если
ссылка ведёт не туда, читатель не может проверить ни одну клетку, - это дефект публикации, а не
оформления. Скрипт ничего не правит: для каждого литерала QUANT/MODELS он печатает ВСЕ строки
первичника, где это число встречается в строке таблицы, и помечает те, где в той же строке
названы модель и квант клетки.

Запуск: python chart_literal_anchors_2026-11-11.py [файл первичника ...]
Без аргументов - profiles.md, все сетки docs/measurements и сводный отчёт 11.11.
"""
from __future__ import annotations

import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import make_compare_charts as mc  # noqa: E402

ROOT = pathlib.Path(r"C:/Projects/Strata-3060Ti")
DEFAULT = [ROOT / "harness/reports/profiles.md"] + sorted((ROOT / "docs/measurements").glob("*.md")) + \
          [ROOT / "docs/reports/2026-11-11-full-measurement-report.md",
           ROOT / "docs/reports/2026-11-11-llama-fork-report.md",
           ROOT / "docs/reports/2026-11-11-strata-fork-report.md"]

WORDS = {"llama|fork|kat|IQ4_XS": ("KAT", "IQ4_XS"),
         "llama|fork|kat|Q5_K_S": ("KAT", "Q5_K_S"),
         "llama|fork|heretic|Q4_K_M": ("heretic", "Q4_K_M"),
         "llama|fork|heretic|Q5_K_S": ("heretic", "Q5_K_S"),
         "llama|fork|hauhau|IQ4_XS": ("HauhauCS", "IQ4_XS"),
         "llama|fork|llmfan|Q5_K_S": ("llmfan", "Q5_K_S"),
         "strata|fork|heretic|Q4_K_M": ("heretic", "Q4_K_M", "Страта")}


def cells():
    for grp, win, q4, t4, l4, q5, t5, l5, _n in mc.QUANT:
        for line, v in ((l4, q4), (l5, q5), (l4, t4), (l5, t5)):
            yield "|".join(x for x in (line.get(k) for k in mc.FKEYS) if x), win, v
    for _name, vals, line in mc.MODELS:
        for w, v in zip(mc.WINDOWS, vals):
            yield "|".join(x for x in (line.get(k) for k in mc.FKEYS) if x), w, v


FLOAT = re.compile(r"\d[\d.,]*")


def row_values(text):
    """Все числа строки таблицы: литерал диаграммы округлён (20.08 -> 20.1), поэтому искать
    надо не точную строку, а число в пределах полтиника."""
    out = []
    for m in FLOAT.finditer(text):
        try:
            out.append(float(m.group(0).replace(",", ".")))
        except ValueError:
            pass
    return out


def main(argv):
    files = [pathlib.Path(p) for p in argv] or [p for p in DEFAULT if p.exists()]
    missing = [p for p in DEFAULT if not p.exists()]
    if missing:
        print("нет файлов первичника: %s" % ", ".join(str(m) for m in missing))
    texts = [(f, f.read_text(encoding="utf-8", errors="replace").splitlines()) for f in files]
    total = hit0 = 0
    for line, win, v in cells():
        if v is None:
            continue
        total += 1
        want = WORDS.get(line, ())
        rows = []
        for f, ls in texts:
            rel = f.relative_to(ROOT).as_posix()
            for i, t in enumerate(ls, 1):
                if not t.strip().startswith("|"):
                    continue
                if any(abs(x - v) <= 0.051 for x in row_values(t)):
                    named = all(w.lower() in t.lower() for w in want) if want else False
                    rows.append("%s:%d%s" % (rel, i, "" if named else " (модель не в этой строке)"))
        print("%-32s %-5s %-8s %d" % (line, win, "%.1f" % v, len(rows)))
        for r in rows[:5]:
            print("        %s" % r)
        if len(rows) > 5:
            print("        ... ещё %d" % (len(rows) - 5))
        if not rows:
            hit0 += 1
            print("        нигде в первичнике - число есть только в литерале скрипта")
    print("клеток с числом: %d, из них не найдено в первичнике: %d" % (total, hit0))
    return 1 if hit0 else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
