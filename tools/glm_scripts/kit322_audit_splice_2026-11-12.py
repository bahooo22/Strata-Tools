#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Вставляет переснятый корпус llama в пару документов аудита §3.1.

Руками 86 строк таблиц не переписывают: ровно на ручной переписке прошлый аудит и попал в
ложнокрасное. Скрипт берёт блок, напечатанный sync_audit_baskets (он уже сверил арифметику
корзин), и заменяет им прежний корпус llama - от заголовка `### llama.cpp` до следующего
раздела. Контроли двусторонние: заголовков llama ровно один, следующий раздел найден, число
строк коммитов в новом блоке равно тому, что называет сама шапка, и ни одна строка прежнего
диапазона (3d94ffe4..956591f45) не остаётся в документе.

Запуск: python -X utf8 kit322_audit_splice_2026-11-12.py [--write]
Коды: 0 вставлено (или показано без --write), 1 контроль не пройден, 2 вход не читается.
"""
from __future__ import annotations

import argparse
import pathlib
import re
import sys

DOCS = {
    "ru": pathlib.Path("C:/Projects/Strata-3060Ti/docs/upstream/2026-11-11-sync-audit.md"),
    "en": pathlib.Path("C:/Projects/Strata-3060Ti/docs/upstream/2026-11-11-sync-audit.en.md"),
}
BLOCKS = {
    "ru": pathlib.Path("E:/eXample/Documents/Source/Github/_work_with_llm/glm"
                       "/2026-11-12_session/baskets-ru.txt"),
    "en": pathlib.Path("E:/eXample/Documents/Source/Github/_work_with_llm/glm"
                       "/2026-11-12_session/baskets-en.txt"),
}
OLD_RANGE = "3d94ffe4..956591f45"
NEW_RANGE = "3d94ffe4..7bcbc04fb"
NEW_MERGE = "c8b1899f9"
ROW_RE = re.compile(r"^\| `[0-9a-f]{9}` \|")
HEAD_RE = re.compile(r"^### llama\.cpp \(origin/master -> ")


def norm_lines(path: pathlib.Path) -> list[str]:
    txt = path.read_text(encoding="utf-8-sig")
    return [ln.rstrip("\r") for ln in txt.splitlines()]


def block_start(lines: list[str]) -> int:
    idx = [i for i, ln in enumerate(lines) if HEAD_RE.match(ln)]
    if len(idx) != 1:
        raise ValueError("заголовков llama %d (ждём 1)" % len(idx))
    return idx[0]


def next_section(lines: list[str], start: int) -> int:
    for i in range(start + 1, len(lines)):
        if lines[i].startswith("## "):
            return i
    raise ValueError("после строки %d нет следующего раздела" % (start + 1))


def check_counts(header: str, rows: int, lang: str) -> list[str]:
    bad = []
    m = re.search(r"(?:коммитов|commits) (\d+), (?:мержей|merges) (\d+), "
                  r"(?:своих|own) (\d+)", header)
    if not m:
        return ["в шапке не читается тройка коммитов/мержей/своих"]
    n, merges, own = (int(x) for x in m.groups())
    if n != merges + own:
        bad.append("шапка: %d != %d + %d" % (n, merges, own))
    b = re.search(r"(?:корзина|basket) 1 = (\d+), (?:корзина|basket) 2 = (\d+), "
                  r"(?:корзина|basket) 3 = (\d+), (?:сумма|sum) (\d+)", header)
    if not b:
        return bad + ["в шапке не читается сумма корзин"]
    c1, c2, c3, total = (int(x) for x in b.groups())
    if c1 + c2 + c3 != total or total != own:
        bad.append("корзины: %d+%d+%d=%d, своих %d" % (c1, c2, c3, total, own))
    # Строки коммитов в блоке: корзины 1 и 2 дают по строке, корзина 3 - остаток.
    if rows != total:
        bad.append("в блоке %d строк коммитов, шапка называет %d" % (rows, total))
    if ("СХОДИТСЯ" if lang == "ru" else "SUMS MATCH") not in header:
        bad.append("в шапке нет вердикта сходимости")
    return bad


def splice(lang: str, write: bool) -> int:
    try:
        doc_lines = norm_lines(DOCS[lang])
        blk_lines = norm_lines(BLOCKS[lang])
    except OSError as exc:
        print("ВХОД НЕЧИТАЕМ %s: %s" % (lang, exc))
        return 2
    start = block_start(blk_lines)
    header = blk_lines[start]
    blk = blk_lines[start:]
    while blk and not blk[-1].strip():
        blk.pop()
    rows = sum(1 for ln in blk if ROW_RE.match(ln))
    bad = check_counts(header, rows, lang)
    if bad:
        for x in bad:
            print("КОНТРОЛЬ (%s): %s" % (lang, x))
        return 1

    d_start = block_start(doc_lines)
    d_end = next_section(doc_lines, d_start)
    old_rows = sum(1 for ln in doc_lines[d_start:d_end] if ROW_RE.match(ln))
    tail = doc_lines[d_end:]
    # Раздел, следующий за корпусом, обязан начаться с пустой строки после заголовка:
    # блок добавляем с одним переводом, чтобы не склеить таблицу с `##`.
    new = doc_lines[:d_start] + blk + [""] + tail
    for tip in (OLD_RANGE,):
        hits = [i + 1 for i, ln in enumerate(new) if tip in ln]
        if hits:
            print("КОНТРОЛЬ (%s): в документе остался прежний диапазон меры %s на строках %s"
                  % (lang, tip, hits))
            return 1
    joined = "\n".join(new)
    if NEW_RANGE not in joined:
        print("КОНТРОЛЬ (%s): новый диапазон %s не назван ни в одной строке" % (lang, NEW_RANGE))
        return 1
    if NEW_MERGE not in joined:
        print("КОНТРОЛЬ (%s): носитель %s не назван - сначала правится шапка «Резюме»"
              % (lang, NEW_MERGE))
        return 1
    print("%s: корпус llama %d строк (было %d), блок %d строк вместо %d, раздел `%s` "
          "переехал на %d" % (lang, rows, old_rows, len(blk), d_end - d_start,
                              header[:40], d_start + 1))
    print("   шапка: %s" % header)
    if write:
        nl = "\r\n" if "\r\n" in DOCS[lang].read_text(encoding="utf-8") else "\n"
        DOCS[lang].write_text(nl.join(new) + nl, encoding="utf-8", newline="")
        print("   записано: %s" % DOCS[lang])
    else:
        print("   режим показа: правок нет (нужен --write)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    rc = 0
    for lang in ("ru", "en"):
        r = splice(lang, a.write)
        rc = rc or r
    return rc


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
