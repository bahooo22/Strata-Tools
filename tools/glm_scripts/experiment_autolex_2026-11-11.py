#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Эксперимент §2.5 (волна 3): авто-якоря из документов разделов + правила суммы.

Контроль — лучший вариант волны 2 (SUM_LEAD 1.3, nudge 1.1). Затем тот же вариант с
автословарём (вес 0.5 и 1.0). Корпус labelcheck в обучении словаря не участвует.
Запуск: python -X utf8 experiment_autolex_2026-11-11.py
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
LEX = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session/auto-lexicon.json")


def run(label, mutate=None):
    ap = importlib.reload(importlib.import_module("ap_exp"))
    ap.SUM_LEAD, ap.SUM_LEAD_NUDGE, ap.CONTRADICT = 1.3, 1.1, 0
    if mutate:
        mutate(ap)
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
    print("%-26s section %5.1f %%  tags %5.1f %%  промахи: %s"
          % (label, 100.0 * sec_ok / n, 100.0 * tag_sum / n, " ".join(misses)))
    return sec_ok / n, tag_sum / n


def add_lex(weight):
    def mut(ap):
        ap.FEATURES = list(ap.FEATURES) + ap.apply_auto_lexicon(LEX, weight=weight, top_n=20)
    return mut


def main() -> int:
    run("контроль: sum 1.3/nudge 1.1")
    run("авто 0.5", add_lex(0.5))
    run("авто 1.0", add_lex(1.0))
    run("авто 1.5", add_lex(1.5))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
