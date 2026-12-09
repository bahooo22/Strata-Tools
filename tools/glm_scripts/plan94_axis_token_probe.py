"""Контроль правки реестра якорей для слепой сверки #94 (носитель r8).

Меряет, что меняет ОДИН новый токен в `project-anchors-2026-12-03.files.json`:
пересобирает атрибуцию функций самого носителя (`axis_of_path` / `score_axis` /
`attribute`) на почанговом снимке `--scan --out` и печатает только chunk_id,
оси и числа - абсолютные пути в вывод не попадают.

Запуск:
    python -X utf8 plan94_axis_token_probe.py                 # базовый токен-лист
    python -X utf8 plan94_axis_token_probe.py --axis llama-cpp --token tools/packaging/kit

Ограничение меры: пересобираются только карточки с `basis: measured`; наследованные
(сигнал 4) не пересчитываются, потому что `prev` в снимке не воспроизводится.
"""

import argparse
import json
import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8")

HERE = pathlib.Path(__file__).resolve().parent
SESSION = HERE.parent / "2026-12-03_session" / "plan94-g1"
CARRIER = pathlib.Path(r"C:/Projects/Strata-3060Ti/tmp/plan94-acc4/distill_jsonl.py")
ANCHORS = pathlib.Path(r"C:/Projects/Strata-3060Ti/docs/meta/project-anchors-2026-12-03.files.json")
BLIND = {"A": "blind-20-episodes.json", "B": "blind20-setB-episodes.json"}


def episodes(tag):
    raw = json.loads((SESSION / f"scan-answer-set{tag}.json").read_text(encoding="utf-8"))
    if isinstance(raw, list):
        return raw
    for key in ("chunks", "episodes", "records", "rows", "items"):
        if isinstance(raw.get(key), list):
            return raw[key]
    raise SystemExit(f"снимок {tag}: неизвестная схема {list(raw)[:8]}")


def blind_ids(tag):
    raw = json.loads((SESSION / BLIND[tag]).read_text(encoding="utf-8"))
    rows = raw if isinstance(raw, list) else (raw.get("episodes") or raw.get("rows") or [])
    return {str(r.get("chunk_id", "")): r.get("n") for r in rows}


def as_ep(rec):
    return {
        "mutation_paths": set(rec.get("mutation_paths") or {}),
        "anchor_paths": set(rec.get("anchor_paths") or {}),
        "cwd": set(rec.get("cwd") or []),
        "branches": set(rec.get("branches") or []),
    }


def run(mod, recs, reg, blind):
    out = {}
    for rec in recs:
        cid = str(rec.get("chunk_id", ""))
        att = rec.get("attribution") or {}
        if att.get("basis") != "measured":
            continue
        new = mod.attribute(as_ep(rec), reg, prev=None)
        out[cid] = (new.get("project"), new.get("points"), blind.get(cid), att.get("project"))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--axis", default="llama-cpp")
    ap.add_argument("--token", action="append",
                    help="повторяемый; без него - пара pack_kit.ps1 + kit-build.yml")
    ap.add_argument("--priority", type=int, default=1)
    a = ap.parse_args()

    sys.path.insert(0, str(CARRIER.parent))
    mod = __import__(CARRIER.stem, fromlist=["attribute"])
    base = mod.load_anchors(str(ANCHORS))
    patched = json.loads(ANCHORS.read_text(encoding="utf-8"))
    hit = next((x for x in patched["anchors"] if x.get("axis") == a.axis), None)
    if hit is None:
        hit = {"axis": a.axis, "priority": a.priority, "pathTokens": []}
        patched["anchors"].append(hit)
    want = a.token or ["pack_kit.ps1", "kit-build.yml"]
    have = [t.lower() for t in hit["pathTokens"]]
    hit["pathTokens"] = hit["pathTokens"] + [t for t in want if t.lower() not in have]
    axes2 = []
    for x in patched.get("anchors", []):
        axes2.append({"axis": x.get("axis"), "priority": x.get("priority", 9),
                      "tokens": [t.lower() for t in x.get("pathTokens", [])]})
    patched_reg = {"axes": axes2,
                   "relocate": {r["from"].lower(): r["to"] for r in patched.get("relocations", [])},
                   "theme": [t.lower() for t in patched.get("themeOnlyTokens", [])],
                   "thresholds": patched.get("thresholds", {})}

    print(f"токены: axis={a.axis} priority={a.priority} {" ".join(want)}")
    for tag in ("A", "B"):
        recs = episodes(tag)
        cur = run(mod, recs, base, blind_ids(tag))  # записано носителем
        rebuilt = run(mod, recs, base, blind_ids(tag))
        new = run(mod, recs, patched_reg, blind_ids(tag))
        flips = [(k, rebuilt[k], new[k]) for k in rebuilt if rebuilt[k][0] != new[k][0]]
        lost = [f for f in flips if f[1][2] is not None]
        print(f"набор {tag}: пересобрано measured {len(cur)} из {len(recs)} | "
              f"переехало осей {len(flips)} ({100.0 * len(flips) / max(1, len(rebuilt)):.1f} %) | "
              f"из них в слепом наборе {len(lost)}")
        agree = sum(1 for k in rebuilt if rebuilt[k][0] == cur[k][0])
        print(f"   воспроизводимость записи против пересчёта базовым реестром: {agree} из {len(cur)}")
        for k, c, n in sorted(flips, key=lambda x: (x[1][2] is None, x[0])):
            where = f"слепая n={c[2]}" if c[2] is not None else "вне слепого"
            print(f"   {k[:12]} {c[0]} -> {n[0]} | очки {c[1]}->{n[1]} | {where}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
