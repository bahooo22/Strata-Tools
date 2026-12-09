#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Аудит путей GGUF в документации и лончерах: каждый путь -> где встречается -> есть ли файл.

Использование: python -X utf8 gguf_path_audit.py [--root C:\\Projects\\Strata-3060Ti]
Обходит docs/, harness/, README* , исключая .git, архивные копии помечает отдельным флагом.
Для каждого уникального пути печатает число файлов, число строк и факт наличия файла на диске
(с размером в ГиБ). Пути нормализует: слэши -> обратные, верхний регистр диска.
"""

import os
import re
import sys
from collections import defaultdict

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

RE_GGUF = re.compile(r"[A-Za-z]:[\\/][^\s\"'`|)<>]*?\.gguf", re.IGNORECASE)
SKIP_DIRS = {".git", "build", "build-master", "build-verify", ".venv", "__pycache__"}
SUBTREES = ("docs", "harness", ".")
GIB = 1024 ** 3


def norm(p):
    p = p.replace("/", "\\")
    p = re.sub(r"\\{2,}", r"\\", p)  # JSON-экранирование: D:\\Strata и D:\Strata - один путь
    return p[0].upper() + p[1:]


def selftest():
    """Саботаж-контроль: JSON-экранирование сворачивается, путь из строки достаётся целиком."""
    cases = [
        (norm(r"D:\\\\Strata\\\\models\\\\a.gguf"), r"D:\Strata\models\a.gguf"),
        (norm(r"d:/Strata/models/a.gguf"), r"D:\Strata\models\a.gguf"),
        (RE_GGUF.search(r'set "MODEL=D:\Strata\models\x\y-Q4_K_M.gguf" ;').group(0),
         r"D:\Strata\models\x\y-Q4_K_M.gguf"),
    ]
    bad = [(a, b) for a, b in cases if a != b]
    for a, b in bad:
        print("  САБОТАЖ: %r != %r" % (a, b))
    print("саботаж-контроль мерки: %s" % ("НЕ пойман" if bad else "пойман"))
    return 1 if bad else 0


def main():
    root = r"C:\Projects\Strata-3060Ti"
    if "--selftest" in sys.argv:
        return selftest()
    if "--root" in sys.argv:
        root = sys.argv[sys.argv.index("--root") + 1]
    hits = defaultdict(list)
    # Область по заказу: docs/, harness/ и README* в корне. Engine-каталоги и artifacts не обходим.
    walk_roots = [os.path.join(root, "docs"), os.path.join(root, "harness")]
    readme_files = [os.path.join(root, f) for f in os.listdir(root)
                    if f.lower().startswith("readme") and os.path.isfile(os.path.join(root, f))]
    for base in walk_roots:
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
            for fn in filenames:
                if not fn.lower().endswith((".md", ".bat", ".json", ".py", ".txt", ".js")):
                    continue
                path = os.path.join(dirpath, fn)
                try:
                    text = open(path, encoding="utf-8", errors="replace").read()
                except OSError as e:
                    print("  не прочитан %s: %s" % (path, e))
                    continue
                for n, line in enumerate(text.splitlines(), 1):
                    for m in RE_GGUF.finditer(line):
                        hits[norm(m.group(0))].append((os.path.relpath(path, root), n, fn.endswith(".js")))
    print("уникальных путей GGUF: %d\n" % len(hits))
    missing = 0
    for p in sorted(hits, key=lambda x: (-len(hits[x]), x)):
        where = hits[p]
        files = sorted({w for w, _, _ in where})
        derived = sum(1 for _, _, d in where if d)
        ok = os.path.exists(p)
        size = ("%.2f ГиБ" % (os.path.getsize(p) / GIB)) if ok else "НЕТ ФАЙЛА"
        if not ok:
            missing += 1
        print("%s" % p)
        print("  %s | файлов %d, строк %d (из них в собранном data.js: %d)" % (size, len(files), len(where), derived))
        for f in files[:12]:
            lines = sorted({t[1] for t in where if t[0] == f})
            print("    %s:%s" % (f, ",".join(str(x) for x in lines[:14]) +
                                 ("… ещё %d" % (len(lines) - 14) if len(lines) > 14 else "")))
        if len(files) > 12:
            print("    … ещё %d файлов" % (len(files) - 12))
    print("\nпутей без файла на диске: %d" % missing)
    return 0


if __name__ == "__main__":
    sys.exit(main())
