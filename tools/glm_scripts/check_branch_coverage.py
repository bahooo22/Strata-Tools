#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Полнота сборочной ветки: какие локальные ветки вошли в all-build-2026-11-09, а какие нет.

Мерка по СОДЕРЖАНИЮ (git cherry, patch-id), а не по предкам: cherry-pick и merge дают другой хеш,
и ancestor-проверка объявляет патч отсутствующим, когда его код уже в дереве. Для каждой ветки
считаются коммиты без эквивалента в целевой («+» у git cherry) и с эквивалентом («-»).
"""

import pathlib
import subprocess
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REPO = pathlib.Path(r"E:\eXample\Documents\Source\Github\Strata-3060Ti\engine-all")
TARGET = "all-build-2026-11-09"


def git(*args):
    p = subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return p.returncode, (p.stdout or "").strip(), (p.stderr or "").strip()


def main():
    rc, head, _ = git("rev-parse", "--short", TARGET)
    if rc:
        print("ветка %s не найдена" % TARGET)
        return 2
    rc, subject, _ = git("log", "-1", "--format=%s", TARGET)
    print("целевая ветка: %s %s — %s" % (TARGET, head, subject))

    rc, refs, _ = git("for-each-ref", "--format=%(refname:short) %(objectname:short)", "refs/heads")
    rows = []
    for line in refs.splitlines():
        parts = line.split()
        if len(parts) != 2:
            continue
        name, tip = parts
        if name == TARGET:
            continue
        rc_ch, cherry, _ = git("cherry", TARGET, name)
        plus = [l for l in cherry.splitlines() if l.startswith("+ ")]
        minus = [l for l in cherry.splitlines() if l.startswith("- ")]
        rows.append((name, tip, "вошла" if not plus else "НЕ вошла", len(plus), len(minus), plus))

    print("\n%-34s %-10s %-9s %10s %10s" % ("ветка", "tip", "статус", "без эквив.", "с эквив."))
    missing = 0
    for name, tip, status, nplus, nminus, plus in sorted(rows, key=lambda r: (r[2] != "НЕ вошла", r[0])):
        print("%-34s %-10s %-9s %10d %10d" % (name, tip, status, nplus, nminus))
        if plus:
            missing += 1
            for l in plus[:12]:
                sha = l.split()[1]
                _, subj, _ = git("log", "-1", "--format=%s", sha)
                print("    + %s %s" % (sha[:8], subj))
    print("\nветок всего: %d, из них с патчами без эквивалента в сборочной: %d" % (len(rows), missing))

    for base in ("main", "origin/main"):
        rc_b, _, _ = git("rev-parse", "--verify", base)
        if rc_b:
            print("%s: нет такой ссылки" % base)
            continue
        rc_ch, cherry, _ = git("cherry", TARGET, base)
        plus = [l for l in cherry.splitlines() if l.startswith("+ ")]
        print("%s: патчей без эквивалента в сборочной: %d" % (base, len(plus)))
        for l in plus[:25]:
            sha = l.split()[1]
            _, subj, _ = git("log", "-1", "--format=%s", sha)
            print("   + %s %s" % (sha[:8], subj))
    return 0


if __name__ == "__main__":
    sys.exit(main())