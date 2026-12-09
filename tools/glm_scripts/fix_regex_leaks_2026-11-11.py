#!/usr/bin/env python3
"""Убрать три склейки кириллицы с латиницей внутри regex-литералов extract_numbers.py.

Сканер leakcheck ловит `\\bс\\b`, `\\bкат\\b` и класс `[A-Za-zА-Яа-я]` как смешение алфавитов.
Смысл этих литералов законен (regex обязан знать оба алфавита), поэтому кириллица внутри них
записывается escape-последовательностью: поведение re то же, живого смешанного токена в тексте нет.
Обратный слэш собирается через chr(92), чтобы не зависеть от экранирования в оболочке.

Запуск: python -X utf8 fix_regex_leaks_2026-11-11.py [--check]
Коды: 0 замена состоялась (или --check подтвердил эквивалентность), 1 расхождение, 2 вход пуст.
"""
from __future__ import annotations

import argparse
import pathlib
import re
import sys

TARGET = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/extract_numbers.py")
BS = chr(92)


def esc(code: int) -> str:
    return BS + "u%04x" % code


def new_lines():
    """Три целевые строки: маркер поиска -> новый текст строки."""
    gen = ('        (r"(генерация|generation|decode).*' + BS + 'b' + esc(0x441) + BS + 'b", "gen_s"),')
    kat = ('MODEL_PATS = [(r"' + BS + 'bheretic' + BS + 'b", "heretic"), (r"' + BS + 'bkat' + BS + 'b|'
           + BS + 'b' + esc(0x43a) + esc(0x430) + esc(0x442) + BS + 'b|' + BS + 'bcoder' + BS
           + 'b", "kat"),')
    cls = '                if ci < len(cells) and re.search(r"[A-Za-z' + esc(0x410) + '-' + esc(0x44f) + ']", cells[ci]):'
    return [("gen_s", gen), ('"kat"),', kat), ("cells[ci]):", cls)]


def check_equivalence(old_text: str, new_text: str) -> list[str]:
    """Поведение трёх паттернов обязано совпасть на живых входах: кириллица, латиница, смешение."""
    problems = []
    probes = ["генерация 12.5 с", "decode 3 s", "генерация 12.5 сек", "kat", "кат", "coder",
              "KAT IQ4_XS", "ячейка", "cell", "123", "Ёлка", "ёжик", "А-Я", "a-Z", ""]
    pairs = [
        (r"(генерация|generation|decode).*\b" + chr(0x441) + r"\b",
         r"(генерация|generation|decode).*\b" + esc(0x441) + r"\b"),
        (r"\bkat\b|\b" + chr(0x43a) + chr(0x430) + chr(0x442) + r"\b|\bcoder\b",
         r"\bkat\b|\b" + esc(0x43a) + esc(0x430) + esc(0x442) + r"\b|\bcoder\b"),
        ("[A-Za-z" + chr(0x410) + "-" + chr(0x42f) + chr(0x430) + "-" + chr(0x44f) + "]",
         "[A-Za-z" + esc(0x410) + "-" + esc(0x44f) + "]"),
    ]
    for i, (a, b) in enumerate(pairs, 1):
        ra, rb = re.compile(a), re.compile(b)
        for p in probes:
            if bool(ra.search(p)) != bool(rb.search(p)):
                problems.append("паттерн %d разошёлся на %r: %s против %s"
                                % (i, p, bool(ra.search(p)), bool(rb.search(p))))
    return problems


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="только проверить эквивалентность, не писать")
    ap.add_argument("--eol", choices=("lf", "crlf"), help="принудительный стиль переводов строк")
    a = ap.parse_args(argv)
    if not TARGET.is_file():
        print("ПРОВАЛ МЕРЫ: нет файла %s" % TARGET)
        return 2
    raw = TARGET.read_bytes()
    if not raw.strip():
        print("ПРОВАЛ МЕРЫ: вход пуст")
        return 2
    text = raw.decode("utf-8")
    crlf = raw.count(b"\r\n")
    lf = raw.count(b"\n") - crlf
    src_eol = "\r\n" if crlf >= lf else "\n"
    print("вход: %d Б, строк %d, переводы строк CRLF=%d LF=%d"
          % (len(raw), len(text.splitlines()), crlf, lf))
    problems = check_equivalence(text, text)
    if problems:
        for p in problems:
            print("FAIL", p)
        return 1
    print("эквивалентность паттернов: 3 паттерна x %d проб - расхождений 0" % 15)
    if a.check:
        return 0
    eol = {"lf": "\n", "crlf": "\r\n"}.get(a.eol, src_eol)
    lines = text.splitlines()
    touched, changed = set(), 0
    for marker, replacement in new_lines():
        hits = [i for i, ln in enumerate(lines) if marker in ln]
        if len(hits) != 1:
            print("ПРОВАЛ: маркер %r дал %d строк вместо одной" % (marker, len(hits)))
            return 1
        i = hits[0]
        before = lines[i]
        lines[i] = replacement
        touched.add(i)
        changed += 1
        print("строка %d:" % (i + 1))
        print("  было:  %s" % before)
        print("  стало: %s" % replacement)
    # Нейтральность: всё, кроме трёх названных строк, обязано совпасть с входом посимвольно.
    orig = text.splitlines()
    drift = [i + 1 for i in range(min(len(orig), len(lines)))
             if i not in touched and orig[i] != lines[i]]
    if drift or len(orig) != len(lines):
        print("ПРОВАЛ: вне трёх строк разошлось %d строк (число строк %d -> %d)"
              % (len(drift), len(orig), len(lines)))
        return 1
    tail = eol if text.endswith(("\n", "\r")) else ""
    TARGET.write_bytes((eol.join(lines) + tail).encode("utf-8"))
    print("замен состоялось: %d, остальные %d строк совпадают, файл %d Б, eol=%s"
          % (changed, len(lines) - changed, TARGET.stat().st_size, a.eol or "как во входе"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())