#!/usr/bin/env python3
"""Мера синхронности SVG-копий: витрина docs/assets против копий в обоих форках.

Почему нужна: `make_progress_charts.py --selftest` сверяет вывод только с docs/assets и на этом
зеленеет, хотя копия в engine/docs/assets может нести старые подписи (так и случилось 10.11:
progress-96k.svg и windows-vram.svg разошлись на две строки текста). Мера обязана краснеть на
любом расхождении общей копии, а не только на расхождении с генератором.

Каталоги и их роли:
  docs/assets                      витрина, источник истины для копий;
  engine/docs/assets               копия форка Strata (README ссылается на неё);
  llama.cpp/bench-3060ti/assets    копия форка llama.cpp (только графики, относящиеся к нему).

Пропуск файла в копии - не расхождение: не каждый график относится к обоим форкам. Расхождение -
это один и тот же базовый путь с разным sha1. Пустой вход (0 SVG во всех каталогах) = rc 2.

Запуск: python -X utf8 chart_sync_check_2026-11-11.py [--root C:/Projects/Strata-3060Ti] [--json ФАЙЛ]
Коды: 0 совпадает, 1 есть расхождения, 2 проверка не состоялась.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(r"C:/Projects/Strata-3060Ti")
CATS = ("docs/assets", "engine/docs/assets", "llama.cpp/bench-3060ti/assets")


def inventory(root: pathlib.Path):
    out = {}
    for cat in CATS:
        d = root / cat
        if not d.is_dir():
            out[cat] = None
            continue
        files = {}
        for p in sorted(d.glob("*.svg")):
            raw = p.read_bytes()
            files[p.name] = {"bytes": len(raw), "sha1": hashlib.sha1(raw).hexdigest()}
        out[cat] = files
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--json", help="записать инвентарь и вердикт в файл (артефакт сеанса)")
    a = ap.parse_args(argv)
    root = pathlib.Path(a.root)
    inv = inventory(root)
    src = inv[CATS[0]]
    if not src:
        print("ПРОВАЛ МЕРЫ: в %s нет ни одного SVG - сверка не состоялась" % (root / CATS[0]))
        return 2
    print("витрина %s: %d SVG" % (CATS[0], len(src)))
    mismatch, missing = [], []
    for cat in CATS[1:]:
        files = inv[cat]
        if files is None:
            print("  %s: каталога нет" % cat)
            missing.append(cat)
            continue
        common = sorted(set(src) & set(files))
        diff = [n for n in common if src[n]["sha1"] != files[n]["sha1"]]
        only = sorted(set(src) - set(files))
        print("  %s: %d SVG, общих %d, расхождений %d, только в витрине %d"
              % (cat, len(files), len(common), len(diff), len(only)))
        for n in diff:
            print("    РАСХОДИТСЯ %s: витрина %s (%d Б), копия %s (%d Б)"
                  % (n, src[n]["sha1"][:12], src[n]["bytes"],
                     files[n]["sha1"][:12], files[n]["bytes"]))
        for n in only:
            print("    нет копии: %s" % n)
        mismatch += ["%s/%s" % (cat, n) for n in diff]
    verdict = {"root": str(root), "inventory": inv, "mismatch": mismatch,
               "missing_cats": missing, "rc": 1 if mismatch else 0}
    if a.json:
        p = pathlib.Path(a.json)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(verdict, ensure_ascii=False, indent=2), encoding="utf-8")
        print("артефакт:", p, p.stat().st_size, "Б")
    print("ИТОГ: расхождений %d, каталогов без копии %d" % (len(mismatch), len(missing)))
    return verdict["rc"]


if __name__ == "__main__":
    raise SystemExit(main())