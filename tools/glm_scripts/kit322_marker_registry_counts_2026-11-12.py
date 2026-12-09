#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Мера: сколько маркеров и носителей в реестре patch-markers.json, против текста README.

Печатает размеры входа; пустой реестр = rc=2 (проверка не состоялась).
"""
import json
import sys

P = r"C:\Projects\Strata-3060Ti\engine\packaging\kit\ci\patch-markers.json"


def main():
    with open(P, encoding="utf-8") as f:
        raw = f.read()
    print(f"реестр: {len(raw)} Б")
    d = json.loads(raw)
    eng = d.get("engines") or {}
    if not isinstance(eng, dict) or not eng:
        print("ИТОГ: реестр пуст - мера не состоялась")
        return 2
    rc = 0
    for name, e in eng.items():
        lst = e.get("list", [])
        carriers = e.get("carriers", [])
        print(f"engine={name}")
        print(f"  поле markers={e.get('markers')}  commits_ours={e.get('commits_ours')}"
              f"  ours_unique={e.get('ours_unique')}")
        print(f"  commits_with_marker={e.get('commits_with_marker')}")
        print(f"  carriers={len(carriers)} {carriers}")
        print(f"  записей маркеров в list={len(lst)}")
        uniq = {}
        for m in lst:
            uniq.setdefault(m.get("carrier", "?"), 0)
            uniq[m.get("carrier", "?")] += 1
        print(f"  маркеров по носителям: {uniq}")
        if not lst or not carriers:
            print("  ИТОГ: пустой носитель или список - мера не состоялась по этому движку")
            rc = 2
    print(f"ИТОГ: движков {len(eng)}, rc={rc}")
    return rc


if __name__ == "__main__":
    sys.exit(main())
