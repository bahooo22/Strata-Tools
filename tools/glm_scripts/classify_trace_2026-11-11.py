#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Трассировка решения по эталонному корпусу: почему автоматика выбрала именно так.

Печатает по каждому из 40 сегментов: тему запроса, итог сегмента, три скоринг-окна
(тема / тело / итог) и финальный вердикт с трассой. Нужно ответить на один вопрос:
промахи по разделу — это «победил не тот» или «не решилась», и живёт ли вообще в
сайдкарте поле outcome после правок парсера.
"""
import json
import os
import sys

ROOT = "C:/Projects/Strata-3060Ti"
sys.path.insert(0, os.path.join(ROOT, "docs"))
CORPUS = ("E:/eXample/Documents/Source/Github/_work_with_llm/"
          "glm/2026-11-11_session/label-corpus.json")

import inbox_autopilot as ap  # noqa: E402


def rank(sc, n=3):
    return sorted(((v, k) for k, v in sc.items() if v > 0), reverse=True)[:n]


def line(prefix, sc):
    got = rank(sc)
    return "%s: %s" % (prefix, ", ".join("%s +%.2f" % (k, v) for v, k in got) or "пусто")


def main():
    root = ap.Root(os.path.join(ROOT, "docs"))
    corpus = json.load(open(CORPUS, encoding="utf-8"))
    entries = list(ap.iter_inbox(root))
    rules, secs, tpcs = ap.load_rules(root), ap.allowed_sections(root), ap.topics_of()
    ap.fit_idf(entries)
    by_id = {}
    for e in entries:
        ap.classify(e, rules, secs, tpcs, ap.MIN_CONFIDENCE)
        by_id[e["id"]] = e

    live = sum(1 for c in corpus if (by_id.get(c["id"], {}).get("outcome") or "").strip())
    body_sizes = [len(ap.wide_text(by_id[c["id"]])) for c in corpus if c["id"] in by_id]
    print("сегментов корпуса: %d, с непустым итогом: %d" % (len(corpus), live))
    print("тело корпуса: медиана %d, макс %d знаков (TAG_BODY_MAX=%d)"
          % (sorted(body_sizes)[len(body_sizes) // 2], max(body_sizes), ap.TAG_BODY_MAX))
    print()

    for c in corpus:
        e = by_id.get(c["id"])
        if e is None:
            print("%s: НЕТ В САЙДКАРТЕ" % c["id"][:6])
            continue
        topic = e.get("topic") or ""
        out = (e.get("outcome") or "").replace("\n", " ")
        st, _1, _2, _3, _4 = ap.scores_of(topic, secs, ap.TOPIC_FEATURES, ap._IDF_TOPIC)
        sb, _5, _6, _7, db = ap.scores_of(ap.wide_text(e), secs, ap.FEATURES, ap._IDF_BODY)
        so, _8, _9, _10, _11 = ap.scores_of(out, secs, ap.FEATURES, ap._IDF_BODY)
        mark = "" if e["section"] == c.get("section") else "  <== МИМО"
        print("--- %s  ждём=%-13s получили=%-13s conf %.2f  теги %s%s"
              % (c["id"][:6], c.get("section"), e["section"], e.get("confidence", 0),
                 ",".join(e.get("tags") or []) or "—", mark))
        print("    тема: %s" % topic[:100])
        print("    итог: %s" % (out[:110] if out else "ПУСТ"))
        print("    " + line("окно темы ", st))
        print("    " + line("окно тела ", sb))
        print("    " + line("окно итога", so))
        print("    плотн. тела: %s" % ", ".join(
            "%s %.2f" % (k, v) for k, v in sorted(db.items(), key=lambda kv: -kv[1])[:3]))
        for t in (e.get("trace") or []):
            print("      трасса: %s" % t[:130])
        print()

    print("пороги: TOPIC_MIN=%s BODY_ANCHOR_MIN=%s BODY_DENSITY_MIN=%s BODY_LEAD=%s "
          "OUTCOME_MIN=%s OUTCOME_LEAD=%s MIN_CONF=%s"
          % (ap.TOPIC_MIN, ap.BODY_ANCHOR_MIN, ap.BODY_DENSITY_MIN, ap.BODY_LEAD,
             ap.OUTCOME_MIN, ap.OUTCOME_LEAD, ap.MIN_CONFIDENCE))


if __name__ == "__main__":
    main()
