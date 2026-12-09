#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Сверка (+N/-M) тела коммита с numstat произвольного диапазона.

Штатная мера ритуала (skills/russian-commit-body-ritual/scripts/check_body.py) умеет два носителя:
`git diff --numstat HEAD -- <пути>` (до коммита) и `git show --numstat` (после). Для merge-коммита
оба молчат: `git show --numstat` у слияния пуст по определению, а рабочее дерево уже равно HEAD,
поэтому diff даёт 0 путей и мера оборачивается «CHECK FAILED: empty input». Пустой вход - провал
меры, а не «цифр нет», так что для мержа нужен носитель `HEAD^1 HEAD`: ровно то сравнение, чьи
цифры и пишутся в теле.

Заодно двусторонняя сверка: путь из numstat, не упомянутый в теле, считается расхождением - иначе
тело могло бы описывать одну вершину, а цифры относиться к другой.

Запуск: python -X utf8 kit322_merge_body_check.py <файл-тела> [--cwd РЕПО] [--range 'HEAD^1 HEAD']
Коды: 0 цифры согласованы, 1 расхождения, 2 нет входа или мера не состоялась.
"""
from __future__ import annotations

import argparse
import io
import re
import subprocess
import sys

BULLET = re.compile(r"^\s*[-*]\s+`?(?P<path>[^`\n]+?)`?\s*\(\+(?P<add>\d+)/-(?P<del>\d+)\)")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("body")
    ap.add_argument("--cwd", default=r"C:/Projects/Strata-3060Ti/llama-kit")
    ap.add_argument("--range", dest="rng", default="HEAD^1 HEAD")
    a = ap.parse_args()

    try:
        text = io.open(a.body, encoding="utf-8", errors="replace").read()
    except OSError as exc:
        print("CHECK FAILED: не читается файл тела: %s" % exc)
        return 2

    entries = []
    for no, line in enumerate(text.splitlines(), 1):
        m = BULLET.match(line)
        if m:
            entries.append((no, m.group("path").strip(), m.group("add"), m.group("del")))

    proc = subprocess.run(["git", "-C", a.cwd, "diff", "--numstat"] + a.rng.split(),
                          capture_output=True, text=True)
    if proc.returncode != 0:
        print("CHECK FAILED: git rc=%d: %s" % (proc.returncode, proc.stderr.strip()))
        return 2

    diff = {}
    for line in proc.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) < 3:
            continue
        path, add, dele = "\t".join(parts[2:]), parts[0], parts[1]
        diff.setdefault(path, []).append((add, dele))

    print("range=%s  lines_checked=%d  paths_in_body=%d  paths_in_numstat=%d"
          % (a.rng, len(text.splitlines()), len(entries), len(diff)))
    if not entries or not diff:
        print("CHECK FAILED: пустой вход - тело или numstat; согласия это не доказывает")
        return 2

    problems = 0
    for no, path, add, dele in entries:
        if path not in diff:
            problems += 1
            print("ПУТИ НЕТ В NUMSTAT: L%d %s (+%s/-%s)" % (no, path, add, dele))
        elif (add, dele) not in diff[path]:
            problems += 1
            seen = " ".join("(+%s/-%s)" % p for p in diff[path])
            print("Цифра НЕ СВЕРЕНА: L%d %s тело(+%s/-%s) git%s" % (no, path, add, dele, seen))
    mentioned = {e[1] for e in entries}
    for path, pairs in diff.items():
        if path not in mentioned:
            problems += 1
            seen = " ".join("(+%s/-%s)" % p for p in pairs)
            print("ПУТИ НЕТ В ТЕЛЕ: %s %s" % (path, seen))

    tot_add = sum(int(p[0]) for ps in diff.values() for p in ps if p[0].isdigit())
    tot_del = sum(int(p[1]) for ps in diff.values() for p in ps if p[1].isdigit())
    print("numstat итоги: путей %d, +%d/-%d" % (len(diff), tot_add, tot_del))
    if problems:
        print("BODY MISMATCH: %d" % problems)
        return 1
    print("BODY OK (paths=%d)" % len(entries))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
