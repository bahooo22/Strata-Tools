#!/usr/bin/env python3
"""Инвентарь того, что реально измерено, перед тем как рисовать 12 графиков.

Печатает: по каждому jsonl в дереве витрины — число записей, поля-рычаги и их значения;
по реестру — структуру узлов; по каталогу сессий — файлы с разбором коммитов (нужны для
waterfall). Ничего не пишет и не меняет: это разведка, чтобы ни один график не рисовал
кривую там, где измерения нет.
"""
import collections
import json
import pathlib
import sys

GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
REPO = pathlib.Path(r"C:\Projects\Strata-3060Ti")
BENCH = REPO / "artifacts" / "benchmarks"
DATA = GLM / "2026-11-10_session" / "evolution-data.json"
LEVERS = ("window", "ctx", "ncmoe", "ub", "b", "tb", "kv", "kv-type", "mtp", "fa", "super",
          "n", "att", "att-mb", "answer", "tag", "engine", "model", "reserve", "build", "variant")


def jsonl_probe(path: pathlib.Path) -> None:
    keys = collections.Counter()
    lever_vals = collections.defaultdict(collections.Counter)
    n = 0
    pp_present = 0
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            lever_vals["_broken_json"]["x"] += 1
            continue
        if not isinstance(rec, dict):
            continue
        n += 1
        keys.update(rec.keys())
        if rec.get("pp") is not None:
            pp_present += 1
        for k in LEVERS:
            if k in rec and rec[k] is not None:
                lever_vals[k][str(rec[k])] += 1
    print(f"\n### {path.name} | записей {n} | с pp {pp_present}")
    print(f"    поля: {', '.join(sorted(keys))}")
    for k in LEVERS:
        if k in lever_vals:
            vals = lever_vals[k]
            head = ", ".join(f"{v}×{c}" for v, c in sorted(vals.items())[:12])
            more = f" … (+{len(vals) - 12})" if len(vals) > 12 else ""
            print(f"    {k}: {head}{more}")


def registry_probe() -> None:
    data = json.loads(DATA.read_text(encoding="utf-8"))
    print("\n=== реестр ===")
    print(f"ключи: {', '.join(sorted(data))}")
    for key in ("grid", "q3", "q3_profile", "stock_ladder", "needles", "off_prompt"):
        val = data.get(key)
        if isinstance(val, list) and val:
            sub = sorted({k for row in val for k in row})
            print(f"{key}: {len(val)} шт, поля: {', '.join(sub)}")
        elif isinstance(val, dict):
            print(f"{key}: {len(val)} наборов: {', '.join(sorted(val))}")
    if data.get("needles"):
        print("пример иглы: " + json.dumps(data["needles"][0], ensure_ascii=False)[:400])
    if data.get("off_prompt"):
        print("пример off_prompt: " + json.dumps(data["off_prompt"][0], ensure_ascii=False)[:400])
    if data.get("ab"):
        for name, blk in data["ab"].items():
            variants = blk.get("variants") or []
            fields = sorted({k for v in variants for k in v})
            print(f"A/B {name}: вариантов {len(variants)}, поля: {', '.join(fields)}")
            print("    варианты: " + ", ".join(str(v.get("variant")) for v in variants))
    wins = collections.Counter()
    for row in data.get("grid", []):
        wins[row["label"]] = sum(1 for c in row["cells"] if c.get("point"))
    print("линии сетки (точек):")
    for label, cnt in wins.items():
        print(f"    {cnt:>2}  {label}")
    dates = collections.Counter(c["point"]["date"] for row in data.get("grid", [])
                                for c in row["cells"] if c.get("point"))
    print("съёмочные дни сетки: " + ", ".join(f"{d}×{c}" for d, c in sorted(dates.items())))


def commit_files() -> None:
    print("\n=== файлы с разбором коммитов ===")
    for p in sorted(GLM.rglob("*.md")):
        low = p.name.lower()
        if any(t in low for t in ("commit", "evolution", "waterfall", "commits")):
            print(f"    {p}  ({p.stat().st_size} Б)")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    files = sorted(BENCH.glob("*.jsonl"))
    print(f"первичников в {BENCH}: {len(files)}")
    for f in files:
        jsonl_probe(f)
    registry_probe()
    commit_files()
    return 0


if __name__ == "__main__":
    sys.exit(main())
