#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Зонд промахов --labelcheck: по каждому расхождению печатает тему, итог, trace и якоря тела.

Нужен, чтобы чинить признаки по доказательству, а не подгонять порог или эталонный корпус.
Ничего не пишет в docs/: только читает inbox и печатает разбор в stdout.

Запуск: python -X utf8 labelcheck_probe_2026-11-11.py [--ids id1,id2] [--body N]
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

DOCS = pathlib.Path(r"C:/Projects/Strata-3060Ti/docs")
CORPUS = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session/label-corpus.json")
sys.path.insert(0, str(DOCS))
import inbox_autopilot as ia  # noqa: E402
import parse_inbox as pi  # noqa: E402,F401


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids", help="только эти id через запятую")
    ap.add_argument("--body", type=int, default=0, help="печатать N знаков тела (0 — не печатать)")
    ap.add_argument("--all", action="store_true", help="все сегменты корпуса, а не только промахи")
    a = ap.parse_args(argv)
    corpus = json.loads(CORPUS.read_text(encoding="utf-8"))
    want = {c["id"]: c for c in corpus}
    only = set(a.ids.split(",")) if a.ids else None
    root = ia.Root(DOCS)
    entries = list(ia.iter_inbox(root))
    if not entries:
        print("ПРОВАЛ МЕРЫ: inbox пуст — разбирать нечего")
        return 2
    ia.fit_idf(entries)
    topics = ia.topics_of()
    allowed = ia.allowed_sections(root)
    rules = ia.load_rules(root)
    shown = 0
    for e in entries:
        eid = e.get("id")
        if eid not in want or (only and eid not in only):
            continue
        c = want[eid]
        got = ia.classify(dict(e), rules, allowed, topics)
        sec, tags = got.get("section"), got.get("tags") or []
        miss_sec = sec != c["section"]
        miss_tags = sorted(tags) != sorted(c.get("tags") or [])
        if not (a.all or miss_sec or miss_tags):
            continue
        shown += 1
        print("=" * 100)
        print("id %s  %s" % (eid, e.get("name") or e.get("src") or ""))
        print("ждём: раздел %-13s теги %-28s язык %s" % (c["section"], ",".join(c.get("tags") or []) or "—", c.get("lang")))
        print("получили: раздел %-13s теги %-28s уверенность %s" % (sec, ",".join(tags) or "—", got.get("confidence")))
        print("разметка почему: %s" % c.get("why", ""))
        print("тема реплики: %s" % (ia.raw(e, "topic") or "")[:700])
        print("итог сегмента: %s" % (ia.raw(e, "outcome") or "")[:700])
        body = ia.wide_text(e)
        print("тело: %d знаков, has_numbers=%s" % (len(body), e.get("has_numbers")))
        sc_b, _tr, _h, _a, den_b = ia.scores_of(body, allowed, ia.FEATURES, ia._IDF_BODY)
        top_den = sorted(den_b.items(), key=lambda kv: -kv[1])[:5]
        print("плотность на 10 КБ: %s; порог %0.2f, отрыв x%0.1f"
              % (", ".join("%s %0.2f" % kv for kv in top_den), ia.BODY_DENSITY_MIN, ia.BODY_LEAD))
        for s, ph in sorted((got.get("_anchors") or {}).items()):
            print("  якоря %-13s %s" % (s, ",".join(sorted(set(ph))[:12])))
        print("trace:")
        for t in got.get("trace") or []:
            print("   ", t[:220])
        if a.body:
            print("тело (первые %d знаков):" % a.body)
            print(body[:a.body])
    print("=" * 100)
    print("разобрано сегментов: %d из %d в корпусе" % (shown, len(want)))
    return 0 if shown else 1


if __name__ == "__main__":
    raise SystemExit(main())