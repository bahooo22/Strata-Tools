#!/usr/bin/env python3
"""Пары «путь был -> путь стал» по диффу harness, для сверки тела коммита.

Печатает по строке на изменённый gguf-путь: `файл  БЫЛ  СТАЛ` (только имена файлов
модели, каталог отброшен - он в теле не нужен) плюс numstat того же файла. Читает
`git diff -U0` и `git diff --numstat`, ничего не пишет.

    python -X utf8 harness_diff_pairs_2026-11-16.py [КОРЕНЬ]
"""
from __future__ import annotations

import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else r"C:\Projects\Strata-3060Ti\harness")
GGUF = re.compile(r"[A-Za-z]:[\\/](?:[^\"',;]*?)[\\/](?P<name>[^\\/\"',;]+\.gguf)")


def git(*args: str) -> str:
    proc = subprocess.run(("git", "-C", str(ROOT), *args),
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if proc.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} rc={proc.returncode}: "
                         f"{proc.stderr.decode('utf-8', 'replace').strip()}")
    return proc.stdout.decode("utf-8", "replace")


def main() -> int:
    numstat: dict[str, tuple[str, str]] = {}
    for line in git("-c", "core.safecrlf=false", "diff", "--numstat").splitlines():
        parts = line.split("\t")
        if len(parts) >= 3:
            numstat[parts[2]] = (parts[0], parts[1])

    cur = ""
    old: dict[str, list[str]] = {}
    new: dict[str, list[str]] = {}
    for line in git("-c", "core.safecrlf=false", "diff", "-U0").splitlines():
        if line.startswith("diff --git"):
            cur = line.split(" b/", 1)[1].strip()
            old.setdefault(cur, [])
            new.setdefault(cur, [])
        elif line[:1] in ("-", "+") and line[1:3] != "--" and line[0:2] != "++":
            for m in GGUF.finditer(line.replace("\\\\", "\\")):
                (old if line[0] == "-" else new)[cur].append(m.group("name"))

    print(f"файлов в numstat: {len(numstat)}   с gguf-правкой: {len([f for f in old if old[f] or new[f]])}")
    for f in sorted(old):
        a, d = numstat.get(f, ("?", "?"))
        same = old[f] == new[f]
        print(f"{f}  (+{a}/-{d}){'  БЕЗ СМЕНЫ ИМЕНИ' if same else ''}")
        for o in old[f]:
            print(f"    был   {o}")
        for n in new[f]:
            print(f"    стал  {n}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
