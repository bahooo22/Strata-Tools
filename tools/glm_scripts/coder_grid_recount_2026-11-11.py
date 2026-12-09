"""Пересъёмка цифр coder-сетки 11.11 из первичника JSONL.

Документ в репозиторий обязан нести числа, снятые с первичника, а не переписанные из сводки:
сводка `coder-grid-acceptance.md` писалась в тот же день руками и уже расходилась по tg 80k.

    python -X utf8 coder_grid_recount_2026-11-11.py          # таблицы по шагам + парные N=4/N=8
    python -X utf8 coder_grid_recount_2026-11-11.py --json    # то же машиночитаемо
"""
from __future__ import annotations

import json
import pathlib
import statistics
import sys
from collections import defaultdict

SRC = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm"
                   r"\2026-11-11_session\coder-grid-2026-11-11.jsonl")


def rows_of(rows: list[dict], step: str) -> list[dict]:
    return [r for r in rows if r.get("step") == step]


def med(vals: list[float]) -> float:
    return round(statistics.median(vals), 1)


def key_of(r: dict) -> tuple:
    """Группировка по смыслу прогона, а не по имени: в именах шагов grid/final сидит суффикс
    повтора (-r1/-r2), поэтому по имени два повтора одного профиля не складываются, а пара
    N=4/N=8 из шага per-window не находится вовсе."""
    return (r["want_ctx"], r["att"], r["super"])


def group_by_key(rows: list[dict]) -> dict:
    out = defaultdict(list)
    for r in rows:
        out[key_of(r)].append(r)
    return out


def main() -> int:
    if not SRC.is_file():
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет первичника %s" % SRC)
        return 2
    rows = json.loads("[" + ",".join(
        l for l in SRC.read_text(encoding="utf-8").splitlines() if l.strip()) + "]")
    print("первичник: %s  записей=%d" % (SRC.name, len(rows)))
    ok = [r for r in rows if r.get("ok")]
    print("записей ok=true: %d, ok=false: %d" % (len(ok), len(rows) - len(ok)))

    res: dict[str, list] = {}

    print("\n=== шаг max: перебор окна ===")
    res["max"] = []
    for r in rows_of(rows, "max"):
        print("   %-16s want_ctx=%-7d n_ctx=%-7s ok=%s  %7.1f / %5.1f  (%.0f с)"
              % (r["name"], r["want_ctx"], r.get("n_ctx"), r["ok"], r["pp"], r["tg"], r["seconds"]))
        res["max"].append(r)

    print("\n=== шаг params-max: свип параметров на 224k ===")
    res["params-max"] = []
    for r in rows_of(rows, "params-max"):
        print("   att=%-4s super=%-2s  %7.1f / %5.1f  окно=%d" %
              (r["att"], r["super"], r["pp"], r["tg"], r["want_ctx"]))
        res["params-max"].append(r)

    for step in ("grid", "per-window", "final"):
        print("\n=== шаг %s: медианы по (окно, att, super) ===" % step)
        g = group_by_key(rows_of(rows, step))
        res[step] = []
        for (w, att, sup), rr in sorted(g.items()):
            p = med([x["pp"] for x in rr])
            t = med([x["tg"] for x in rr])
            print("   окно %-7d att=%-4s super=%-2s  повт=%d  pp=%7.1f  tg=%5.1f  [%s]"
                  % (w, att, sup, len(rr), p, t, " / ".join("%.1f" % x["pp"] for x in rr)))
            res[step].append({"window": w, "att": att, "super": sup, "repeats": len(rr),
                              "pp": p, "tg": t})

    print("\n=== парные N=4 против N=8 при равном окне и att ВНУТРИ одного шага ===")
    res["pairs"] = []
    for step in ("grid", "per-window", "final"):
        g = group_by_key(rows_of(rows, step))
        for (w, att) in sorted({(k[0], k[1]) for k in g}):
            a, b = g.get((w, att, 4)), g.get((w, att, 8))
            if not (a and b):
                continue
            pa, pb = med([x["pp"] for x in a]), med([x["pp"] for x in b])
            ta, tb = med([x["tg"] for x in a]), med([x["tg"] for x in b])
            dp, dt = (pb / pa - 1) * 100, (tb / ta - 1) * 100
            print("   %-11s окно %-7d att=%-4s  N=4 %7.1f/%5.1f  N=8 %7.1f/%5.1f  pp %+.1f %%  tg %+.1f %%"
                  % ("[" + step + "]", w, att, pa, ta, pb, tb, dp, dt))
            res["pairs"].append({"step": step, "window": w, "att": att,
                                 "s4": [pa, ta], "s8": [pb, tb],
                                 "pp_pct": round(dp, 1), "tg_pct": round(dt, 1)})
    if not res["pairs"]:
        print("   ПРОВЕРКА НЕ СОСТОЯЛАСЬ: ни одной пары N=4/N=8 при равном att не найдено")
        return 1

    print("\n=== сетка (шаг grid, везде super 8) против итога (шаг final) по окну ===")
    grid = {x["window"]: x for x in res["grid"]}
    fin = {x["window"]: x for x in res["final"]}
    for w in sorted(set(grid) & set(fin)):
        print("   окно %-7d  grid %7.1f/%5.1f (s%s)  final %7.1f/%5.1f (s%s)  pp %+.1f %%"
              % (w, grid[w]["pp"], grid[w]["tg"], grid[w]["super"],
                 fin[w]["pp"], fin[w]["tg"], fin[w]["super"],
                 (fin[w]["pp"] / grid[w]["pp"] - 1) * 100))

    if "--json" in sys.argv:
        print("\n=== JSON ===")
        print(json.dumps(res, ensure_ascii=False))
    print("\nВЕРДИКТ: цифры пересняты с первичника, записей %d" % len(rows))
    return 0


sys.exit(main())
