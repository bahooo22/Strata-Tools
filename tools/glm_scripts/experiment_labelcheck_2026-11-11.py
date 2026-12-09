#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Эксперимент §2.5: варианты признаков на эталонном корпусе без правки боевого кода.

Печатает для каждого варианта секцию/теги/язык и список промахов по разделу.
Запуск: python -X utf8 experiment_labelcheck_2026-11-11.py
"""
from __future__ import annotations

import importlib
import json
import pathlib
import sys

DOCS = pathlib.Path(r"C:/Projects/Strata-3060Ti/docs")
sys.path.insert(0, str(DOCS))
CORPUS = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session/label-corpus.json")


def run(label, mutate=None):
    ap = importlib.reload(importlib.import_module("inbox_autopilot"))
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
    print("%-38s section %5.1f %%  tags %5.1f %%  промахи: %s"
          % (label, 100.0 * sec_ok / n, 100.0 * tag_sum / n, " ".join(misses)))
    return sec_ok / n, tag_sum / n


def v1(ap):
    ap.FEATURES = list(ap.FEATURES) + [
        ("issues", 2.5, ("/issues", "related: #"), "ссылка на трекер", "якорь")]
    ap.TOPIC_FEATURES = list(ap.TOPIC_FEATURES) + [
        ("issues", 3.0, ("/issues", "related: #"), "ссылка на трекер в реплике", "якорь")]


def v2(ap):
    v1(ap)
    ap.BODY_LEAD = 1.5


def v3(ap):
    v1(ap)
    ap.BODY_DENSITY_MIN = 1.1


def main() -> int:
    run("база")
    run("V1 /issues + related", v1)
    run("V2 V1 + BODY_LEAD 1.5", v2)
    run("V3 V1 + BODY_DENSITY_MIN 1.1", v3)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
