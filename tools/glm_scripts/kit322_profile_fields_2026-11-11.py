#!/usr/bin/env python3
# Точные поля четырёх kitall-профилей для пофайловых буллетов тела коммита.
import io
import json
import os

CFG = r"C:\Projects\Strata-3060Ti\harness\config"
FILES = [
    "strata-kitall-96k-super.json",
    "strata-kitall-96k-fa-super.json",
    "strata-kitall-128k-super.json",
    "strata-kitall-128k-fa-super.json",
]
KEYS = [
    "name", "port", "cwd", "exe", "tokenizer", "lib_dirs",
    "before_load", "before_load_strict", "min_free_vram_mib", "min_free_ram_gib",
    "log", "description", "env", "args",
]

for fn in FILES:
    p = os.path.join(CFG, fn)
    with io.open(p, encoding="utf-8-sig") as fh:
        d = json.load(fh)
    print("=== %s  (lines=%d)" % (fn, len(fh.read().splitlines()) if False else sum(1 for _ in io.open(p, encoding="utf-8-sig"))))
    for k in KEYS:
        if k in d:
            print("    %-20s %s" % (k, d[k]))
    for k in sorted(set(d) - set(KEYS)):
        print("    %-20s %s" % (k, d[k]))
