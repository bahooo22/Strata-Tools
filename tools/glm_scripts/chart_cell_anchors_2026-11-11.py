#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Мера §2.7: якорь каждой клетки двух диаграмм задан явно и проверен по первичнику.

Почему явно, а не поиском: подбор строки по значению числа запрещён планом и на замере 10.11 дал
две ложные привязки - tg 20.3 село в строку про KAT (profiles.md:86), а 18.0 в колонку «слотов»
(:154). Настоящий дефект публикации, который эта мера поймала: клетка heretic Q5_K_S 128k несла
tg 17.8 - это число с 80k (:174, pp 519.7), тогда как 128k снято как 660.5 / 16.4 (:206).

Карта ниже - часть публикации, как подписи и docstring генератора. Мера проверяет по названной
строке три вещи: число стоит в колонке своей метрики, модель клетки названа в строке или её
контексте, окно клетки совпадает с окном строки или её раздела. Расхождение - rc 1, а не «ок».

Запуск: python -X utf8 chart_cell_anchors_2026-11-11.py [--json ФАЙЛ] [--selftest]
Коды: 0 все клетки подтверждены, 1 есть непроверенные, 2 проверка не состоялась (пустая карта).
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = pathlib.Path(r"C:/Projects/Strata-3060Ti")
sys.path.insert(0, str(HERE))
import make_compare_charts as mc  # noqa: E402

P = "harness/reports/profiles.md"


def A(ln, hint=""):
    """Якорь клетки: строка первичника плюс подстрока шапки колонки, если колонок несколько.

    Подсказка обязательна там, где таблица несёт больше одной пары pp/tg: «Страта pp / tg» против
    «llama pp / tg» (:191) и «ncmoe 28/30 (утро)» против «ncmoe 33 (вечер)» (:250). Без неё
    число пришлось бы подбирать по значению, что планом запрещено.
    """
    return "%s:%d|%s" % (P, ln, hint)


# Якоря публикации: линия -> окно -> строка и колонка первичника. Одна строка несёт pp и tg.
ANCHORS = {
    ("llama|fork|kat|IQ4_XS", "64k"): A(193, "llama"),
    ("llama|fork|kat|IQ4_XS", "80k"): A(194, "llama"),
    ("llama|fork|kat|IQ4_XS", "96k"): A(195, "llama"),
    ("llama|fork|kat|IQ4_XS", "128k"): A(196, "llama"),
    ("llama|fork|kat|Q5_K_S", "96k"): A(127),
    ("llama|fork|kat|Q5_K_S", "128k"): A(129),
    ("llama|fork|heretic|Q4_K_M", "64k"): A(252, "ncmoe 33"),
    ("llama|fork|heretic|Q4_K_M", "80k"): A(253, "ncmoe 33"),
    ("llama|fork|heretic|Q4_K_M", "96k"): A(254, "ncmoe 33"),
    ("llama|fork|heretic|Q4_K_M", "128k"): A(255, "ncmoe 33"),
    ("llama|fork|heretic|Q4_K_M", "160k"): A(256, "ncmoe 33"),
    ("llama|fork|heretic|Q5_K_S", "96k"): A(282),
    ("llama|fork|heretic|Q5_K_S", "128k"): A(206),
    ("llama|fork|hauhau|IQ4_XS", "64k"): A(46),
    ("llama|fork|hauhau|IQ4_XS", "80k"): A(59),
    ("llama|fork|hauhau|IQ4_XS", "96k"): A(72),
    ("llama|fork|llmfan|Q5_K_S", "80k"): A(206),
    ("llama|fork|llmfan|Q5_K_S", "96k"): A(128),
    ("llama|fork|llmfan|Q5_K_S", "128k"): A(130),
    ("llama|fork|llmfan|Q5_K_S", "160k"): A(103),
    ("strata|fork|heretic|Q4_K_M", "64k"): A(225),
    ("strata|fork|heretic|Q4_K_M", "80k"): A(226),
    ("strata|fork|heretic|Q4_K_M", "96k"): A(227),
    ("strata|fork|heretic|Q4_K_M", "128k"): A(228),
    ("strata|fork|heretic|Q4_K_M", "160k"): A(229),
}
# llmfan46 Q5_K_S и heretic Q5_K_S - один GGUF (profiles.md:117, :210); имена взаимозаменяемы.
SYNONYMS = {"heretic": ("heretic", "llmfan"), "llmfan": ("llmfan", "heretic"),
            "kat": ("kat", "coder"), "hauhau": ("hauhau", "hauhauCS")}
QUANTS = ("IQ4_XS", "Q4_K_M", "Q5_K_S", "IQ3_S", "Q8_0", "Q4_0", "Q5_1")
WIN_RE = re.compile(r"\b(16|24|32|48|64|80|96|110|122|128|160|176|192|256)k\b", re.I)
NUM_RE = re.compile(r"\d+(?:[.,]\d+)?")
PAIR_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*/\s*(\d+(?:[.,]\d+)?)")
TOL = 0.051


def norm(text: str) -> str:
    """Имена моделей в профилях пишутся и как iq4xs, и как IQ4_XS - сравнение без разделителей."""
    return re.sub(r"[\s_\-]+", "", text.lower())


def fnum(s: str) -> float:
    return float(s.replace(",", "."))


def cells():
    """Клетки диаграмм: (линия, окно, метрика, значение). Порядок - как в генераторе."""
    for grp, win, q4, t4, l4, q5, t5, l5, _n in mc.QUANT:
        for line, unit, v in ((l4, "pp", q4), (l5, "pp", q5), (l4, "tg", t4), (l5, "tg", t5)):
            yield "|".join(x for x in (line.get(k) for k in mc.FKEYS) if x), win, unit, v
    for _name, vals, line in mc.MODELS:
        key = "|".join(x for x in (line.get(k) for k in mc.FKEYS) if x)
        for w, v in zip(mc.WINDOWS, vals):
            yield key, w, "pp", v


def read_lines(rel):
    p = ROOT / rel
    if not p.is_file():
        return None
    return p.read_text(encoding="utf-8", errors="replace").splitlines()


def split_row(t):
    return [c.strip() for c in t.strip().strip("|").split("|")]


def is_sep(t):
    return bool(re.fullmatch(r"[\s:|\-]+", t.strip().strip("|")))


def table_at(ls, i):
    """(шапка, индекс строки в таблице) для табличной строки i; None для прозы."""
    if not ls[i].strip().startswith("|"):
        return None
    start = i
    while start > 0 and ls[start - 1].strip().startswith("|"):
        start -= 1
    if start + 1 >= len(ls) or not is_sep(ls[start + 1]):
        return None
    return split_row(ls[start]), i - start


def metric_columns(header):
    """Индексы колонок pp и tg; парная колонка «pp / tg» даёт один индекс на обе метрики."""
    cols = {"pp": [], "tg": []}
    for i, h in enumerate(header):
        low = h.lower()
        if "pp" in low:
            cols["pp"].append(i)
        if "tg" in low or "decode" in low:
            cols["tg"].append(i)
    return cols


def paragraph(ls, i):
    """Абзац прозы вокруг строки: модель и окно могут стоять в соседней строке того же абзаца."""
    a = i
    while a > 0 and ls[a - 1].strip() and not ls[a - 1].strip().startswith("|"):
        a -= 1
    b = i
    while b + 1 < len(ls) and ls[b + 1].strip() and not ls[b + 1].strip().startswith("|"):
        b += 1
    return "\n".join(ls[a:b + 1]), a


def heading_above(ls, i):
    for j in range(i, -1, -1):
        if ls[j].lstrip().startswith("#"):
            return ls[j]
    return ""


def context_window(ls, i, row_text):
    """Окно строки: из самой строки, иначе из заголовка её раздела или шапки таблицы."""
    hits = WIN_RE.findall(row_text)
    if hits:
        return [h.lower() + "k" for h in hits]
    head = heading_above(ls, i)
    return [h.lower() + "k" for h in WIN_RE.findall(head)]


def table_intro(ls, i):
    """Абзац-подпись над таблицей: модель часто названа именно там, а не в строке (:186, :243)."""
    tab = table_at(ls, i)
    if not tab:
        return ""
    _header, pos = tab
    j = i - pos - 1
    while j >= 0 and not ls[j].strip():
        j -= 1
    out = []
    while j >= 0 and ls[j].strip() and not ls[j].lstrip().startswith("#") \
            and not ls[j].strip().startswith("|"):
        out.append(ls[j])
        j -= 1
    return "\n".join(reversed(out))


def metric_values(ls, i, unit, hint=""):
    """Числа своей метрики в названной строке и колонке.

    Колонка берётся по шапке: явная pp/tg, а если шапка называет рычаг (ncmoe 28/30 против
    ncmoe 33), то пара «pp / tg» внутри колонки, выбранной подстрокой hint. Несколько подходящих
    колонок без hint - не выбор, а отказ: число нельзя угадывать.
    """
    t = ls[i]
    tab = table_at(ls, i)
    out = []
    if tab:
        header, _pos = tab
        row = split_row(t)
        idxs = [c for c in metric_columns(header).get(unit, []) if c < len(row)]
        if not idxs:
            idxs = [c for c, cell in enumerate(row)
                    if PAIR_RE.search(cell.replace("**", "").replace("`", ""))]
        if hint:
            idxs = [c for c in idxs if c < len(header) and hint.lower() in header[c].lower()]
        if not idxs:
            return out
        if len(idxs) > 1 and not hint:
            return out
        for ci in idxs:
            cell = row[ci].replace("**", "").replace("`", "")
            nums = NUM_RE.findall(cell)
            if "/" in cell and len(nums) >= 2:
                out.append(fnum(nums[0] if unit == "pp" else nums[1]))
            elif nums:
                out.extend(fnum(x) for x in nums)
        return out
    para, _a = paragraph(ls, i)
    for m in PAIR_RE.finditer(para.replace("**", "")):
        out.append(fnum(m.group(1) if unit == "pp" else m.group(2)))
    return out


def model_named(text, line):
    parts = line.split("|")
    model = parts[2] if len(parts) > 2 else ""
    quant = parts[3] if len(parts) > 3 else ""
    names = SYNONYMS.get(model, (model,))
    n = norm(text)
    if not any(norm(x) in n for x in names if x):
        return False, "модель %s не названа" % model
    named_quants = [q for q in QUANTS if norm(q) in n]
    if quant and named_quants and norm(quant) not in [norm(q) for q in named_quants]:
        return False, "в контексте другой квант: %s" % ",".join(named_quants)
    return True, ""


def check_cell(ls, i, line, win, unit, value, hint=""):
    """Три проверки по названной строке: число своей метрики в своей колонке, модель, окно."""
    problems = []
    vals = metric_values(ls, i, unit, hint)
    if not vals:
        problems.append("в строке нет колонки метрики %s%s" % (unit, " по подсказке %r" % hint if hint else ""))
    elif not any(abs(v - float(value)) <= TOL for v in vals):
        problems.append("%s=%s нет среди значений метрики (%s)"
                        % (unit, value, ",".join("%.2f" % v for v in vals[:6])))
    tab = table_at(ls, i)
    if tab:
        header, _ = tab
        ctx = "\n".join([ls[i], " ".join(header), heading_above(ls, i), table_intro(ls, i)])
        row_text = ls[i]
    else:
        para, _a = paragraph(ls, i)
        ctx = "\n".join([para, heading_above(ls, i)])
        row_text = para
    ok, why = model_named(ctx, line)
    if not ok:
        problems.append(why)
    wins = context_window(ls, i, row_text)
    if win.lower() not in wins:
        problems.append("окно %s не подтверждено (в контексте: %s)" % (win, ",".join(wins) or "-"))
    return problems


def run_map(anchors):
    rows, cache = [], {}
    for line, win, unit, value in cells():
        if value is None:
            continue
        anchor = anchors.get((line, win))
        if not anchor:
            rows.append({"line": line, "window": win, "unit": unit, "value": value,
                         "anchor": None, "problems": ["якорь клетки не задан"]})
            continue
        ctx, _, hint = anchor.partition("|")
        rel, _, ln = ctx.rpartition(":")
        if rel not in cache:
            cache[rel] = read_lines(rel)
        ls = cache[rel]
        if ls is None:
            rows.append({"line": line, "window": win, "unit": unit, "value": value,
                         "anchor": ctx, "problems": ["первичник не найден"]})
            continue
        i = int(ln) - 1
        if not 0 <= i < len(ls):
            rows.append({"line": line, "window": win, "unit": unit, "value": value,
                         "anchor": ctx, "problems": ["строка вне файла"]})
            continue
        problems = check_cell(ls, i, line, win, unit, value, hint)
        rows.append({"line": line, "window": win, "unit": unit, "value": value,
                     "anchor": ctx, "column_hint": hint, "problems": problems})
    return rows


def selftest():
    ok = total = 0

    def check(name, cond, detail=""):
        nonlocal ok, total
        total += 1
        print("%s  %s%s" % ("PASS" if cond else "FAIL", name, (" | " + detail) if detail else ""))
        if cond:
            ok += 1

    rows = run_map(ANCHORS)
    check("мера непустая: клеток с числом больше нуля", len(rows) > 0, "клеток %d" % len(rows))
    bad = [r for r in rows if r["problems"]]
    check("каждая клетка подтверждена числом, моделью и окном", not bad,
          "; ".join("%s %s %s: %s" % (r["line"], r["window"], r["unit"], r["problems"][0])
                    for r in bad[:4]))
    # Саботаж 1: якорь клетки уезжает в строку другого окна - проверка окна обязана поймать.
    wrong = dict(ANCHORS)
    wrong[("llama|fork|heretic|Q5_K_S", "128k")] = P + ":174"
    caught = [r for r in run_map(wrong)
              if r["line"] == "llama|fork|heretic|Q5_K_S" and r["window"] == "128k" and r["problems"]]
    check("саботаж: tg 17.8 с 80k не принимается за клетку 128k", bool(caught),
          str(caught[0]["problems"][:2] if caught else []))
    # Саботаж 2: значение клетки подменено - число перестаёт стоять в колонке метрики.
    import copy
    saved = copy.deepcopy(mc.QUANT)
    try:
        mc.QUANT[3] = (saved[3][0], saved[3][1], saved[3][2], saved[3][3], saved[3][4],
                       saved[3][5], saved[3][6] + 50.0, saved[3][7], saved[3][8])
        caught2 = [r for r in run_map(ANCHORS) if r["problems"] and r["unit"] == "tg"
                   and r["line"] == "llama|fork|heretic|Q5_K_S" and r["window"] == "128k"]
        check("саботаж: подменённое на +50 число не стоит в своей колонке", bool(caught2),
              str(caught2[0]["problems"][:1] if caught2 else []))
    finally:
        mc.QUANT[:] = saved
    check("пустая карта - провал меры, а не «чисто»", not run_map({}) or
          all(r["problems"] for r in run_map({})), "клеток без якоря %d" % len(run_map({})))
    print("самопроверка: %d/%d зелёных, клеток %d" % (ok, total, len(rows)))
    return 0 if ok == total else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", help="записать вердикт по каждой клетке (артефакт сеанса)")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if not ANCHORS:
        print("ПРОВАЛ МЕРЫ: карта якорей пуста - проверка не состоялась")
        return 2
    rows = run_map(ANCHORS)
    if not rows:
        print("ПРОВАЛ МЕРЫ: клеток с числом нет")
        return 2
    bad = [r for r in rows if r["problems"]]
    for r in rows:
        print("%-32s %-5s %-3s %-8s %-34s %s"
              % (r["line"], r["window"], r["unit"], r["value"], r["anchor"] or "-",
                 "ок" if not r["problems"] else "; ".join(r["problems"])))
    print("клеток: %d, подтверждено: %d, непроверенных: %d"
          % (len(rows), len(rows) - len(bad), len(bad)))
    if a.json:
        p = pathlib.Path(a.json)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"cells_total": len(rows), "cells_bad": len(bad), "cells": rows},
                                ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
        print("артефакт:", p, p.stat().st_size, "Б")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())