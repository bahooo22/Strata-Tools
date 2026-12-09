#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Стиль bat-файлов: переносы, BOM, кодировка, рабочая строка запуска, порты и алиасы.

Использование: python -X utf8 bat_style.py <файл> [<файл> ...]
Без аргументов берёт harness/scripts/run_llama_heretic-q4km_*.bat.
"""

import glob
import os
import re
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = r"C:\Projects\Strata-3060Ti"
RE_PORT = re.compile(r"--port\s+(\d+)")
RE_ALIAS = re.compile(r"--alias\s+(\S+)")
RE_CTX = re.compile(r"-c\s+(\d+)")


def probe(path):
    raw = open(path, "rb").read()
    crlf = raw.count(b"\r\n")
    lf = raw.count(b"\n") - crlf
    bom = raw.startswith(b"\xef\xbb\xbf")
    enc = "utf-8"
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        enc = "не utf-8 (cp1251?) "
        text = raw.decode("cp1251", errors="replace")
    lines = text.splitlines()
    exe = [l for l in lines if "llama-server.exe" in l and not l.strip().lower().startswith("rem")]
    work = []
    for i, l in enumerate(lines):
        if l.strip().startswith('"%SERVER%"'):
            j = i
            while j < len(lines):
                work.append(lines[j].strip())
                if not lines[j].rstrip().endswith("^"):
                    break
                j += 1
            break
    print("%s" % os.path.basename(path))
    print("  байт %d, CRLF %d, только LF %d, BOM %s, кодировка %s"
          % (len(raw), crlf, lf, "есть" if bom else "нет", enc.strip()))
    print("  -c %s | порт %s | alias %s"
          % (RE_CTX.search(text).group(1) if RE_CTX.search(text) else "нет",
             RE_PORT.search(text).group(1) if RE_PORT.search(text) else "нет",
             RE_ALIAS.search(text).group(1) if RE_ALIAS.search(text) else "нет"))
    print("  флаг-строка:")
    for l in work:
        print("    %s" % l)
    print("  rem-строка про мерку sum_moe_cache: %s"
          % ("есть (этого файла в дереве нет)" if "sum_moe_cache" in text else "нет"))
    print(" rem-строка про -lv: %s" % ("есть" if "-lv" in text else "нет"))
    if exe:
        print("  строка SERVER: %s" % exe[0].strip())


def main():
    args = sys.argv[1:] or sorted(glob.glob(os.path.join(ROOT, "harness", "scripts", "run_llama_heretic-q4km_*.bat")))
    for p in args:
        probe(p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
