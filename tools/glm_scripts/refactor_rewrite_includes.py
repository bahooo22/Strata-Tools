#!/usr/bin/env python3
"""Точечная замена путей внутри строк `#include "..."` по карте переименований.

Вызов:
  python refactor_rewrite_includes.py --map <карта.json> --path <файл или каталог> [--path ...]
                                      [--dry-run]

Карта JSON: {"старый include": "новый include", ...}. Меняется только содержимое кавычек в
строках `#include "..."`; совпадение точное (весь путь внутри кавычек). Комментарии и
текст кода не затрагиваются.

Код выхода: 0 — замены сделаны (или --dry-run показан список); 2 — ошибка входа.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

INCLUDE_LINE_RE = re.compile(r'^(\s*#\s*include\s*)"([^"]+)"(\s*)$')
TEXT_EXTS = {".cu", ".cuh", ".cpp", ".hpp", ".h", ".hh", ".inc"}


def iter_files(root: Path):
    if root.is_file():
        yield root
        return
    for path in sorted(root.rglob("*")):
        if path.is_file() and path.suffix.lower() in TEXT_EXTS:
            yield path


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Замена путей в include-строках")
    ap.add_argument("--map", required=True, help="JSON-карта {старый: новый}")
    ap.add_argument("--path", action="append", required=True, help="файл или каталог")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    mapping = json.loads(Path(args.map).read_text(encoding="utf-8"))
    roots = [Path(p) for p in args.path]
    missing = [r for r in roots if not r.exists()]
    if missing:
        for r in missing:
            print(f"ERROR: путь не найден: {r}")
        return 2

    total = 0
    touched = 0
    for root in roots:
        for f in iter_files(root):
            lines = f.read_text(encoding="utf-8", errors="surrogateescape").splitlines(keepends=True)
            changed = 0
            out = []
            for line in lines:
                stripped = line.rstrip("\r\n")
                newline = line[len(stripped):]
                m = INCLUDE_LINE_RE.match(stripped)
                if m:
                    old = m.group(2)
                    if old in mapping:
                        new = mapping[old]
                        out.append(f"{m.group(1)}\"{new}\"{m.group(3)}{newline}")
                        changed += 1
                        print(f"  {f}: {old} -> {new}")
                        continue
                out.append(line)
            if changed:
                touched += 1
                total += changed
                if not args.dry_run:
                    f.write_text("".join(out), encoding="utf-8", errors="surrogateescape")
    verb = "НАЙДЕНО" if args.dry_run else "ЗАМЕНЕНО"
    print(f"{verb}: {total} include-строк в {touched} файлах")
    return 0


if __name__ == "__main__":
    sys.exit(main())