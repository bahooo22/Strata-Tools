"""Сводка по журналу скана: что влезает на машину и какой движок это берёт.

    python summarize_scan.py [--max-gib 30] [--only-strata]

Печатает таблицу и группирует по вердикту Страты.
"""
from __future__ import annotations

import argparse
import json
import pathlib

J = pathlib.Path(r"E:\tmp\hf-model-scan.jsonl")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-gib", type=float, default=30.0)
    ap.add_argument("--only-strata", action="store_true")
    a = ap.parse_args()
    rows = [json.loads(line) for line in J.read_text(encoding="utf-8").splitlines() if line.strip()]
    rows = [r for r in rows if r["gib"] <= a.max_gib]
    ok, bad = [], []
    for r in rows:
        f32 = (r.get("f32_bad") or [""])[0]
        dense_bad = "{" in f32 and f32.split("{")[1].split("}")[0].strip() != ""
        good = r["strata"] == "да" and not dense_bad and r.get("arch") == "qwen35moe"
        (ok if good else bad).append(r)
    def show(title: str, items: list[dict]) -> None:
        print(f"\n## {title}: {len(items)}")
        for r in sorted(items, key=lambda x: x["gib"]):
            short = r["repo"].split("/", 1)[-1]
            print(f"  {r['gib']:>5.2f} GiB  {r['arch']:<10} MTP={r['mtp']:<3} {short} :: {r['file']}")
    if not a.only_strata:
        show("Страта берёт (эксперты + плотные)", ok)
        show("Страта не берёт", bad)
    else:
        show("Страта берёт (эксперты + плотные)", ok)
    print(f"\nвсего строк: {len(rows)} (фильтр <= {a.max_gib} GiB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
