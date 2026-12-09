#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Эксперимент §2.5 (волна 2): решение по сумме якорей при неразделённой плотности.

Гоняет labelcheck на копии ap_exp.py (боевой код не меняется) при SUM_LEAD 1.3/1.4/1.5
и на базовом модуле для контроля.
Запуск: python -X utf8 experiment_sumlead_2026-11-11.py
"""
from __future__ import annotations

import importlib
import json
import pathlib
import sys

DOCS = pathlib.Path(r"C:/Projects/Strata-3060Ti/docs")
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(DOCS))
sys.path.insert(0, str(HERE))
CORPUS = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session/label-corpus.json")


def run(label, modname, sum_lead=None, **overrides):
    ap = importlib.reload(importlib.import_module(modname))
    if sum_lead is not None:
        ap.SUM_LEAD = sum_lead
    for k, v in overrides.items():
        setattr(ap, k, v)
    corpus = json.loads(CORPUS.read_text(encoding="utf-8"))
    root = ap.Root(DOCS)
    entries = list(ap.iter_inbox(root))
    ap.fit_idf(entries)
    rules, secs, tpcs = ap.load_rules(root), ap.allowed_sections(root), ap.topics_of()
    by_id = {}
    for e in entries:
        ap.classify(e, rules, secs, tpcs)
        by_id[e["id"]] = e
    sec_ok = tag_sum = n = 0
    misses = []
    for c in corpus:
        e = by_id.get(c.get("id"))
        if e is None:
            continue
        n += 1
        sec_ok += 1 if e["section"] == c.get("section") else 0
        want, got = set(c.get("tags") or []), set(e["tags"])
        if not want and not got:
            f1 = 1.0
        elif not want or not got:
            f1 = 0.0
        else:
            f1 = 2.0 * len(want & got) / (len(want) + len(got))
        tag_sum += f1
        if e["section"] != c.get("section"):
            misses.append("%s:%s->%s" % ((c.get("id") or "")[:6], c.get("section"), e["section"]))
    print("%-24s section %5.1f %%  tags %5.1f %%  промахи: %s"
          % (label, 100.0 * sec_ok / n, 100.0 * tag_sum / n, " ".join(misses)))
    return sec_ok / n, tag_sum / n


def main() -> int:
    run("база", "inbox_autopilot")
    run("sum 1.3 nudge 1.1 no-contra", "ap_exp", 1.3, CONTRADICT=0, SUM_LEAD_NUDGE=1.1)
    run("sum 1.3 nudge 1.3 no-contra", "ap_exp", 1.3, CONTRADICT=0, SUM_LEAD_NUDGE=1.3)
    run("sum 1.3 nudge 1.1 contra", "ap_exp", 1.3, CONTRADICT=1, SUM_LEAD_NUDGE=1.1)
    run("anchor_min 2", "ap_exp", 1.3, CONTRADICT=0, SUM_LEAD_NUDGE=1.1, BODY_ANCHOR_MIN=2)
    run("anchor_min 2 nudge 1.2", "ap_exp", 1.3, CONTRADICT=0, SUM_LEAD_NUDGE=1.2, BODY_ANCHOR_MIN=2)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
