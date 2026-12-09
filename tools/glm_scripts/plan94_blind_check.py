#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Слепая сверка атрибуции distill_jsonl с эталоном ручной разметки A (пункт «Слепая сверка» #94).

Мерка переиспользует сам код-путь сканера (finalize -> attribute_chain), а не копирует логику:
своя копия аттрибуции была бы новым дефектным носителем.

Ключ соединения - chunk_id (форма плана: sha256(sessionId + "\\0" + uuid)[:16]); нумерация строк
в эталоне A на единицу меньше физической, поэтому строки не используются как ключ.

Выход: таблица по записям эталона, доля совпадений project, вырожденный контроль («всегда strata»),
жёсткие проверки заявленных позиций и пригодность набора держать гейт.
"""
import argparse
import collections
import importlib.util
import json
import os
import sys

# метки сигнала: мои печатаемые имена -> нумерованные классы плана (в них размечен эталон)
def to_gold_signal(att):
    if att.get("basis") == "inherited":
        return "4-inherited"
    sig = att.get("signal") or ""
    if "mutation-path" in sig:
        return "1-mutation"
    if "path-anchors" in sig:
        return "2-anchors"
    if "cwd-branch" in sig:
        return "3-cwd"
    return "нет"


def to_gold_project(att, fallback):
    proj = att.get("project")
    if att.get("basis") == "unattributed" or proj == fallback:
        return "не аттрибуровано"
    return proj


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gold", required=True, help="JSON-носитель эталона A (список записей)")
    ap.add_argument("--carrier", required=True, help="JSONL-носитель окон")
    ap.add_argument("--module", default=r"C:/Projects/Strata-3060Ti/tmp/distill94-wt/distill_jsonl.py")
    ap.add_argument("--anchors", default=None)
    ap.add_argument("--gate", type=int, default=18, help="минимум совпадений project (знаменатель = записей эталона)")
    ap.add_argument("--positions", default="ac016180d6d61727:strata,"
                                           "e7fb6681d4276e51:не аттрибуровано,"
                                           "6e1333fd80ccf9c5:не аттрибуровано,"
                                           "38677d0233d614c8:llama-cpp",
                    help="список chunk_id:ожидаемая_ось как жёсткие проверки")
    ap.add_argument("--limit", type=int, default=None,
                    help="ограничить носитель первыми N строками (носителем гейта A)")
    ap.add_argument("--dump", default=None, help="JSON с построчным результатом сверки")
    a = ap.parse_args()

    spec = importlib.util.spec_from_file_location("distill_jsonl", a.module)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    reg = mod.load_anchors(a.anchors) if a.anchors else mod.load_anchors()
    anchors_file = a.anchors or mod.ANCHORS
    fallback = json.load(open(anchors_file, encoding="utf-8")).get("fallback", {}).get("axis", "other")

    gold = json.load(open(a.gold, encoding="utf-8"))
    if isinstance(gold, dict):
        gold = gold.get("episodes", [])
    n = len(gold)

    eps, agg = mod.finalize(a.carrier, reg, None)
    by_id = {e["chunk_id"]: e for e in eps}
    print("носитель: строк %d | байт %d | битых %d | эпизодов закрытых %d"
          % (agg["lines"], agg["bytes"], agg["broken"], len(eps)))
    print("эталон: %d записей | гейт %d/%d | знаменатель - записи эталона, не годные эпизоды"
          % (n, a.gate, n))

    rows, hits, missing = [], 0, 0
    sig_hits = 0
    for g in gold:
        cid = g["chunk_id"]
        e = by_id.get(cid)
        if e is None:
            missing += 1
            rows.append({"chunk_id": cid, "state": "MISS", "gold_project": g["project"],
                         "scan_project": "-", "gold_signal": g["signal"], "scan_signal": "-",
                         "confidence": None, "basis": "-", "start_line": g["start_line"]})
            continue
        att = e["attribution"]
        gp = to_gold_project(att, fallback)
        gs = to_gold_signal(att)
        ok = gp == g["project"]
        hits += ok
        sig_hits += gs == g["signal"]
        rows.append({"chunk_id": cid, "state": "OK" if ok else "РАСХОЖДЕНИЕ",
                     "gold_project": g["project"], "scan_project": gp,
                     "gold_signal": g["signal"], "scan_signal": gs,
                     "confidence": att["confidence"], "basis": att["basis"],
                     "start_line": g["start_line"], "scan_line": e["start_line"],
                     "line_delta": e["start_line"] - g["start_line"]})

    print("%-17s %-6s %-16s %-16s %-13s %-13s %5s %s"
          % ("chunk_id", "сост", "ось A", "ось scan", "сигнал A", "сигнал scan", "дов", "basis"))
    for r in rows:
        print("%-17s %-6s %-16s %-16s %-13s %-13s %5s %s"
              % (r["chunk_id"], r["state"], r["gold_project"], r["scan_project"],
                 r["gold_signal"], r["scan_signal"],
                 ("%0.2f" % r["confidence"]) if r["confidence"] is not None else "н/д", r["basis"]))

    strata_only = sum(1 for g in gold if g["project"] == "strata")
    print("\nсовпадение осей: %d из %d | сигнал: %d из %d | эпизодов не найдено: %d"
          % (hits, n, sig_hits, n, missing))
    print("вырожденный контроль («всегда strata»): %d из %d -> гейт %d %s"
          % (strata_only, n, a.gate, "НЕ держится" if strata_only >= a.gate else "держится (набор пригоден)"))
    deltas = collections.Counter(r.get("line_delta") for r in rows if r["state"] != "MISS")
    print("дельта нумерации строк (scan - эталон): %s" % dict(deltas))

    rc = 0
    if hits < a.gate:
        print("ГЕЙТ: %d < %d -> РАСХОЖДЕНИЕ" % (hits, a.gate))
        rc = 1
    else:
        print("ГЕЙТ: %d >= %d -> OK" % (hits, a.gate))
    for item in [x.strip() for x in a.positions.split(",") if x.strip()]:
        cid, want = item.split(":")
        r = next((x for x in rows if x["chunk_id"] == cid), None)
        if r is None:
            print("позиция %s: НЕТ В ЭТАЛОНЕ/скане -> РАСХОЖДЕНИЕ" % cid)
            rc = 1
            continue
        good = r["scan_project"] == want
        extra = ""
        if want == "не аттрибуровано" and r["confidence"] is not None and r["confidence"] >= 0.6:
            good = False
            extra = " | уверенность %0.2f >= 0.60 при ожидании ручной разметки" % r["confidence"]
        print("позиция %s: ожидалось %-16s получено %-16s -> %s%s"
              % (cid, want, r["scan_project"], "OK" if good else "РАСХОЖДЕНИЕ", extra))
        rc |= not good
    if a.dump:
        json.dump({"gold": os.path.basename(a.gold), "carrier": os.path.basename(a.carrier),
                   "n": n, "gate": a.gate, "hits": hits, "signal_hits": sig_hits,
                   "missing": missing, "strata_only": strata_only, "rows": rows},
                  open(a.dump, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("дамп: %s" % a.dump)
    return rc


if __name__ == "__main__":
    sys.exit(main())
