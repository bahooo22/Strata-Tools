"""Что лежит в реестре чисел перед тем, как по нему писать новый генератор таблиц.

    python -X utf8 probe_report_inputs_2026-11-11.py

Печатает ключи верхнего уровня evolution-data.json, поля первой точки сетки, содержимое ab,
stock_ladder и сводку по off_prompt. Плюс — список jsonl из artifacts\\benchmarks с числом
записей и набором тегов: это вход для `--sweeps`.
"""
from __future__ import annotations

import collections
import json
import pathlib
import sys

DATA = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-10_session\evolution-data.json")
BENCH = pathlib.Path(r"C:\Projects\Strata-3060Ti\artifacts\benchmarks")


def head(title: str) -> None:
    print("\n=== " + title + " ===")


def main() -> int:
    if not DATA.exists():
        print(f"[FAIL] нет реестра: {DATA}")
        return 2
    d = json.loads(DATA.read_text(encoding="utf-8"))
    head("keys")
    for k, v in d.items():
        print(f"  {k}: {type(v).__name__} len={len(v) if hasattr(v, '__len__') else '-'}")

    head("grid row fields")
    print(sorted(d["grid"][0].keys()))
    print("row labels:")
    for r in d["grid"]:
        have = [c["window"] for c in r["cells"] if c.get("point")]
        print(f"  {r['engine']:12} {r['model']:14} {r['label'][:44]:46} окна={have}")

    head("point fields")
    p = next(c["point"] for r in d["grid"] for c in r["cells"] if c.get("point"))
    for k, v in p.items():
        print(f"  {k}: {json.dumps(v, ensure_ascii=False)[:110]}")

    head("q3 record fields")
    for r in d["q3"]:
        print(f"  {r['window']}: keys={sorted(r.keys())} ratio={r.get('ratio')}")

    head("ab")
    for name, v in d["ab"].items():
        print(f"  {name}: path={v.get('path')}")
        for var in v["variants"]:
            print(f"     variant keys={sorted(var.keys())}")
            print(f"        {json.dumps(var, ensure_ascii=False)[:400]}")

    head("stock_ladder")
    for s in d["stock_ladder"]:
        pts = [(p["window"], p.get("pp"), p.get("tg"), p.get("answer")) for p in s["points"]]
        print(f"  {s['label']}")
        print(f"     fields={sorted(s['points'][0].keys())}")
        print(f"     points={pts}")

    head("needles")
    for r in d["needles"]:
        print(f"  {r['run']}: {r['hit']}/{r['total']} fields={sorted(r.keys())}")

    head("off_prompt")
    why = collections.Counter(r.get("why", "") for r in d["off_prompt"])
    for w, c in why.most_common():
        print(f"  {c:4}  {w[:120]}")
    print("  fields:", sorted(d["off_prompt"][0].keys()))

    head("benchmarks jsonl")
    if BENCH.exists():
        total = 0
        tags = collections.Counter()
        for f in sorted(BENCH.glob("*.jsonl")):
            rows = [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]
            total += len(rows)
            for row in rows:
                tags.update(row.get("tags", []) or [])
                keys = sorted(row.keys())
            print(f"  {f.name}: {len(rows)} записей, fields={keys[:14]}")
        print(f"  итого записей {total}, тегов {len(tags)}")
        for t, c in tags.most_common(30):
            print(f"    {c:5} {t}")
    else:
        print(f"  [FAIL] нет каталога {BENCH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
