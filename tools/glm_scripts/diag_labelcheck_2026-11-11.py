#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Полные трассы промахов labelcheck: тема, итог, scores, плотности, тело.

Запуск: python -X utf8 diag_labelcheck_2026-11-11.py
"""
from __future__ import annotations

import json
import pathlib
import sys

DOCS = pathlib.Path(r"C:/Projects/Strata-3060Ti/docs")
sys.path.insert(0, str(DOCS))
import inbox_autopilot as ap  # noqa: E402

CORPUS = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session/label-corpus.json")
MISS_IDS = {"0791c4", "22c1b4", "4d26ed", "638575", "6bcd1f", "8d7e80", "cc36a3", "fe5441"}


def main() -> int:
    corpus = json.loads(CORPUS.read_text(encoding="utf-8"))
    root = ap.Root(DOCS)
    entries = list(ap.iter_inbox(root))
    ap.fit_idf(entries)
    rules, secs, tpcs = ap.load_rules(root), ap.allowed_sections(root), ap.topics_of()
    by_id = {}
    for e in entries:
        ap.classify(e, rules, secs, tpcs)
        by_id[e["id"]] = e
    for c in corpus:
        cid = (c.get("id") or "")[:6]
        if cid not in MISS_IDS:
            continue
        e = by_id.get(c.get("id"))
        if e is None:
            print("%s: НЕТ СЕГМЕНТА" % cid)
            continue
        topic = ap.raw(e, "topic") or ""
        outcome = ap.raw(e, "outcome") or ""
        body = ap.wide_text(e)
        sc_b, tr_b, hits_b, anc_b, den_b = ap.scores_of(body, secs, ap.FEATURES, ap._IDF_BODY)
        sc_t, tr_t, _h_t, _a_t, _d_t = ap.scores_of(topic, secs, ap.TOPIC_FEATURES, ap._IDF_TOPIC)
        sc_o, tr_o, _h_o, _a_o, _d_o = ap.scores_of(outcome, secs, ap.FEATURES, ap._IDF_BODY)
        dens = sorted(((s, round(v, 2)) for s, v in den_b.items() if v > 0), key=lambda kv: -kv[1])[:4]
        print("topic_scores: %s" % {k: round(v, 2) for k, v in sorted(sc_t.items(), key=lambda kv: -kv[1])})
        print("outcome_scores: %s" % {k: round(v, 2) for k, v in sorted(sc_o.items(), key=lambda kv: -kv[1])})
        print("body_scores: %s" % {k: round(v, 2) for k, v in sorted(sc_b.items(), key=lambda kv: -kv[1])})
        print("topic_trace: %s" % tr_t)
        print("=" * 100)
        print("%s want=%s got=%s conf=%s" % (cid, c.get("section"), e["section"], e.get("confidence")))
        print("topic: %r" % topic[:240])
        print("outcome: %r" % outcome[:240])
        print("body=%d знаков; dens=%s" % (len(body), dens))
        print("trace:")
        for t in e.get("trace") or []:
            print("   - %s" % t)
        print("head: %r" % body[:320])
        print("tail: %r" % body[-320:])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
