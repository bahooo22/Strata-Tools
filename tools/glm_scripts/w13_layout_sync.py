#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Sync engine/src/nemochonk/LAYOUT.md file lists with the files actually present.

    python -X utf8 w13_layout_sync.py <repo> [--apply]

For each table row (`| `dir/` | ... | files | ... |`) the row's file cell is extended with
the files present in the directory but not named there (existing order kept, additions appended
in sorted order). Without --apply only reports.
"""
import pathlib
import re
import sys

ROOT = "engine/src/nemochonk"


def main():
    repo = pathlib.Path(sys.argv[1])
    apply = "--apply" in sys.argv[2:]
    p = repo / ROOT / "LAYOUT.md"
    lines = p.read_text(encoding="utf-8").splitlines(keepends=True)
    out = []
    total_files = 0
    for line in lines:
        if not line.startswith("| `") or line.count("|") < 5:
            out.append(line)
            continue
        cells = line.split("|")
        d = cells[1].strip().strip("`")
        dpath = repo / ROOT / d.rstrip("/")
        if not dpath.is_dir():
            out.append(line)
            continue
        names_cell = cells[3]
        listed = re.findall(r"`([^`]+)`", names_cell)
        actual = sorted(f.name for f in dpath.iterdir() if f.is_file())
        missing = [n for n in actual if n not in listed]
        union = listed + missing
        total_files += len(union)
        if missing:
            print("%-14s +%d: %s" % (d, len(missing), ", ".join(missing)))
            if apply:
                new_cell = " " + ", ".join("`%s`" % n for n in union) + " "
                cells[3] = new_cell
                line = "|".join(cells)
        out.append(line)
    if apply:
        text = "".join(out)
        text = re.sub(r"Total: \d+ feature directories, \d+ files\.",
                      "Total: %d feature directories, %d files." %
                      (sum(1 for l in out if l.startswith("| `") and l.count("|") >= 5), total_files), text)
        p.write_text(text, encoding="utf-8", newline="\n")
        print("applied; listed files total:", total_files)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
