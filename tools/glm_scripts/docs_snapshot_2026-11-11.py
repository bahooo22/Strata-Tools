#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Побайтовый слепок дерева docs — мера отката, которая действительно что-то меряет.

Прежний бегунок подставлял под требование плана «дерево docs побайтово как до» вызов
`git status --porcelain -- docs`. Репозитория в корне `C:/Projects/Strata-3060Ti` нет
(`.git` есть у `engine`, `llama.cpp` и их копий, но не у самого каталога), поэтому git
писал fatal в поток ошибок, оба файла слепка оставались пустыми, а сравнение двух пустых
файлов выдавало «OK». Проверка не состоялась, но выглядела зелёной.

Здесь мера настоящая: обход всего дерева (`tree_sha` из автоматики, `inbox/`, `*.tmp` и
кэш байткода уже исключены), по файлу — sha1 содержимого. `make` сохраняет слепок, `cmp`
сравнивает текущее дерево с сохранённым и печатает добавленное, удалённое и изменённое.

Вызов:
  python docs_snapshot_2026-11-11.py make ФАЙЛ_СЛЕПКА [--root КАТАЛОГ]
  python docs_snapshot_2026-11-11.py cmp  ФАЙЛ_СЛЕПКА [--root КАТАЛОГ] [--quiet]
Файл слепка — обычный текстовый дамп вида путь -> контрольная сумма.
Код возврата: 0 — дерево побайтово совпадает, 1 — есть расхождения, 2 — проверка не
состоялась (нет слепка, нет корня, пустой слепок).
"""
import argparse
import json
import os
import sys
from pathlib import Path

DOCS = Path("C:/Projects/Strata-3060Ti/docs")
sys.path.insert(0, str(DOCS))
import inbox_autopilot as ap                      # noqa: E402


def main(argv):
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("mode", choices=["make", "cmp"])
    p.add_argument("snapshot", type=Path, help="файл слепка (json: путь -> sha1)")
    p.add_argument("--root", type=Path, default=None, help="корень docs (по умолчанию рабочий)")
    p.add_argument("--quiet", action="store_true", help="не печатать список расхождений")
    args = p.parse_args(argv)

    root = ap.Root(args.root)
    if not root.docs.is_dir():
        print("нет каталога %s — проверка не состоялась" % root.docs)
        return 2
    now = ap.tree_sha(root)
    if not now:
        print("в %s нет ни одного файла — проверка не состоялась" % root.docs)
        return 2

    if args.mode == "make":
        args.snapshot.parent.mkdir(parents=True, exist_ok=True)
        tmp = args.snapshot.with_name(args.snapshot.name + ".tmp")
        tmp.write_text(json.dumps(now, ensure_ascii=False, indent=1, sort_keys=True),
                       encoding="utf-8", newline="\n")
        os.replace(tmp, args.snapshot)
        print("слепок: %s, файлов %d, байт %d"
              % (args.snapshot, len(now), total_bytes(root, now)))
        return 0

    if not args.snapshot.is_file():
        print("нет слепка %s — проверка не состоялась" % args.snapshot)
        return 2
    try:
        before = json.loads(args.snapshot.read_text(encoding="utf-8"))
    except ValueError as e:
        print("слепок не читается: %s" % e)
        return 2
    if not before:
        print("слепок пуст — проверка не состоялась")
        return 2
    prev = {str(k): v for k, v in before.items()}
    added = sorted(set(now) - set(prev))
    removed = sorted(set(prev) - set(now))
    changed = sorted(k for k in set(now) & set(prev) if now[k] != prev[k])
    print("слепок %s: было %d файлов, стало %d | добавлено %d, удалено %d, изменено %d"
          % (args.snapshot.name, len(prev), len(now), len(added), len(removed), len(changed)))
    if not args.quiet:
        for label, keys in (("добавлено", added), ("удалено", removed), ("изменено", changed)):
            for k in keys[:40]:
                print("  %s: %s" % (label, ap.rel_of(root, k)))
            if len(keys) > 40:
                print("  … и ещё %d (%s)" % (len(keys) - 40, label))
    same = not added and not removed and not changed
    print("вердикт: %s" % ("дерево побайтово как до" if same else "РАСХОЖДЕНИЕ ДЕРЕВА"))
    return 0 if same else 1


def total_bytes(root, snap):
    total = 0
    for k in snap:
        try:
            total += Path(k).stat().st_size
        except OSError:
            pass
    return total


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
