#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Паритет трёх копий исходников комплекта.

Три дерева, а не два: точку истины берёт упаковщик (`harness/kit` - аргумент -KitSrc в pack_kit.ps1),
а пользователь видит копии в форках (`engine/packaging/kit`, `llama.cpp/bench-3060ti/kit`).
Расхождение - тихий дефект: правку `recommend.py` вносят в одно место, а в архив и в форк уезжает
другой файл. Мерка сравнивает побайтово по объединённому списку имён и печатает разницу, а не
«похоже».

Исключения: `run/`, `__pycache__`, `.pytest_cache` и логи - это то, что рождает сам комплект при
прогонах, и в архив он обязан не ехать (списки $EXCLUDE_DIRS/$EXCLUDE_EXT в pack_kit.ps1). Здесь
те же имена не считаются расхождением, а печатаются отдельной строкой: их наличие говорит, что
комплект на этом дереве уже запускался.

Запуск: python -X utf8 kit322_kit_parity_2026-11-11.py
Коды: 0 - исходники идентичны побайтово, 1 - есть расхождения, 2 - нет деревьев (мера не состоялась).
"""
from __future__ import annotations

import hashlib
import pathlib
import sys

R = pathlib.Path(r"C:/Projects/Strata-3060Ti")
BASE = R / "harness" / "kit"
TREES = [("harness/kit (точка истины упаковщика)", BASE),
         ("engine/packaging/kit", R / "engine" / "packaging" / "kit"),
         ("llama.cpp/bench-3060ti/kit", R / "llama.cpp" / "bench-3060ti" / "kit")]
JUNK_DIRS = {"__pycache__", "run", ".pytest_cache", "logs"}
JUNK_EXT = {".log", ".jsonl", ".pyc", ".err", ".tmp"}


def digest(p: pathlib.Path) -> tuple[str, int]:
    data = p.read_bytes()
    return hashlib.sha256(data).hexdigest()[:16], len(data)


def is_junk(rel: pathlib.PurePath) -> bool:
    return bool(JUNK_DIRS & set(rel.parts[:-1])) or rel.suffix in JUNK_EXT


def tree(d: pathlib.Path) -> dict:
    out, junk = {}, []
    for p in sorted(d.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(d)
        if is_junk(rel):
            junk.append(str(rel).replace("\\", "/"))
            continue
        out[str(rel).replace("\\", "/")] = digest(p)
    junk.sort()
    return {"src": out, "junk": junk}


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    missing = [label for label, d in TREES if not d.is_dir()]
    if missing:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет деревьев: %s" % "; ".join(missing))
        return 2
    trees = []
    for label, d in TREES:
        t = tree(d)
        trees.append((label, d, t))
        print("%-42s %s" % (label, d))
        print("   исходников %d, артефактов прогона %d%s"
              % (len(t["src"]), len(t["junk"]),
                 ": " + ", ".join(t["junk"]) if t["junk"] else ""))
    base_label, base_dir, base = trees[0]
    # Зелёный вердикт на пустом входе - ложное «проверено»: если база не содержит исходников,
    # сравнение трёх пустых множеств проходит всегда.
    if len(base["src"]) < 9:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: в базе %d исходников, а ожидаемый состав комплекта - 9"
              % len(base["src"]))
        return 2
    bad = 0
    for label, d, t in trees[1:]:
        names = sorted(set(base["src"]) | set(t["src"]))
        for name in names:
            if name not in base["src"]:
                print("  есть только в %s: %s" % (label, name))
                bad += 1
            elif name not in t["src"]:
                print("  нет в %s: %s" % (label, name))
                bad += 1
            elif base["src"][name] != t["src"][name]:
                print("  РАСХОЖДЕНИЕ %s: база %s (%d Б), копия %s (%d Б)"
                      % (name, base["src"][name][0], base["src"][name][1],
                         t["src"][name][0], t["src"][name][1]))
                bad += 1
    if bad:
        print("ИТОГ: паритета нет, позиций с расхождением %d" % bad)
        return 1
    print("ИТОГ: исходники во всех трёх деревьях идентичны побайтово, файлов %d"
          % len(base["src"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
