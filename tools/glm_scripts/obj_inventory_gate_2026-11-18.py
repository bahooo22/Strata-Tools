#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Сравнивает объектный состав двух деревьев сборки Страты по нормализованным именам.

Зачем: размер exe сам по себе ничего не объясняет (v2 оказался на 36 МиБ меньше head), а
простое сравнение относительных путей врёт - один и тот же mmq-инстанс лежит в
`third_party/strata-llama/ggml/src/ggml-cuda/...` и в `C_/.../llama.cpp/ggml/src/ggml-cuda/...`.
Нормализация режет путь по `ggml-cuda/` и по `.dir/`, поэтому в находках остаются только
реальные различия состава (оверлей trellis, ggml-cpu iqp против tiled).

Возврат: 0 - составы равны; 1 - есть различия (печатаются группами); 3 - дерево не найдено
или в нём нет ни одного .obj (мера не состоялась, а не «равно»).
"""
from __future__ import annotations
import argparse
import collections
import pathlib
import sys

MARK = ("ggml-tq-overlay/", "tq2_t", "tqk6", "tqk7", "tqp5", "tqp6", "tqp7")


def norm(rel: str) -> str:
    """Целевой каталог (.dir) + имя файла, а путь к ggml - только маркер источника."""
    target = rel.split(".dir/", 1)[0] + ".dir" if ".dir/" in rel else "(root)"
    tail = rel.split(".dir/", 1)[1] if ".dir/" in rel else rel
    tail = tail.split("ggml-cuda/", 1)[-1]
    tail = tail.split("ggml/src/ggml-cpu/", 1)[-1]
    tail = tail.split("ggml/src/", 1)[-1]
    return f"{target} :: {tail}"


def inventory(root: pathlib.Path) -> dict[str, int]:
    out: collections.Counter = collections.Counter()
    for p in root.rglob("*.obj"):
        out[norm(p.relative_to(root).as_posix())] += 1
    return dict(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("a", type=pathlib.Path, help="дерево A (эталон, например build-head-1811)")
    ap.add_argument("b", type=pathlib.Path, help="дерево B (проверяемое, например build-api-v2)")
    ap.add_argument("--show", type=int, default=40, metavar="N", help="сколько находок печатать")
    args = ap.parse_args()

    for tag, root in (("A", args.a), ("B", args.b)):
        if not root.is_dir():
            print(f"ОТКАЗ: дерево {tag} не найдено: {root}")
            return 3
    ia, ib = inventory(args.a), inventory(args.b)
    if not ia or not ib:
        print(f"ОТКАЗ: в A {len(ia)} obj, в B {len(ib)} obj - меры не состоялось")
        return 3

    only_a = sorted(set(ia) - set(ib))
    only_b = sorted(set(ib) - set(ia))
    print(f"A={args.a.name}: {len(ia)} объектов   B={args.b.name}: {len(ib)} объектов")
    print(f"только в A: {len(only_a)}   только в B: {len(only_b)}")
    for label, lst in (("A", only_a), ("B", only_b)):
        for x in lst[: args.show]:
            star = "  <== trellis" if any(m in x for m in MARK) else ""
            print(f"  только-{label}: {x}{star}")
        if len(lst) > args.show:
            print(f"  ... ещё {len(lst) - args.show}")
    if not only_a and not only_b:
        print("состав равны")
        return 0
    print("РАЗЛИЧИЕ СОСТАВА - ноги несравнимы без пометки")
    return 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
