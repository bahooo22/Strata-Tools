#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Снимок контрольных сумм дерева docs: доказательство «до/после» для переносов и откатов.

Пишет {относительный путь: sha1} в JSON. data.js исключён: он производный и пересобирается
отдельно. Сравнение двух снимков — в этом же скрипте по --compare.

Запуск: python -X utf8 docs_tree_snapshot_2026-11-11.py --out ФАЙЛ [--compare ДРУГОЙ]
Коды: 0 снимок снят (или сравнение совпало), 1 расхождения при --compare, 2 вход пуст.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib

DOCS = pathlib.Path(r"C:/Projects/Strata-3060Ti/docs")


def snapshot(root: pathlib.Path):
    out = {}
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        if ".git" in p.parts or p.name == "data.js":
            continue
        out[p.relative_to(root).as_posix()] = hashlib.sha1(p.read_bytes()).hexdigest()
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    ap.add_argument("--compare")
    a = ap.parse_args(argv)
    if a.compare:
        base = json.loads(pathlib.Path(a.compare).read_text(encoding="utf-8"))
        now = snapshot(DOCS)
        if not base or not now:
            print("ПРОВАЛ МЕРЫ: пустой снимок — сравнение не состоялось")
            return 2
        removed = sorted(set(base) - set(now))
        added = sorted(set(now) - set(base))
        changed = sorted(k for k in set(base) & set(now) if base[k] != now[k])
        print("снимок %s: файлов %d; сейчас %d" % (a.compare, len(base), len(now)))
        print("появилось %d, исчезло %d, изменено %d" % (len(added), len(removed), len(changed)))
        for k in (added + removed + changed)[:12]:
            print("   ", k)
        return 0 if not (removed or added or changed) else 1
    if not a.out:
        print("нужен --out или --compare")
        return 2
    snap = snapshot(DOCS)
    if not snap:
        print("ПРОВАЛ МЕРЫ: дерево пусто — снимок не снят")
        return 2
    p = pathlib.Path(a.out)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(snap, ensure_ascii=False, indent=0), encoding="utf-8", newline="\n")
    print("снимок: %s (%d файлов, %d Б)" % (p, len(snap), p.stat().st_size))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())