#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Аудит промахов тегов labelcheck: подтверждает ли текст ожидаемый тег.

Для каждого сегмента корпуса с расхождением тегов печатает:
  want/got — множества разметки и конвейера;
  req-фразы — контрольные фразы ожидаемых тем в окне «реплика + итог»;
  body-фразы — те же фразы в первых 8000 и 20000 знаках тела.
Правило разбора: если ожидаемый тег не подтверждается ни одним окном, разметка тега
пересматривается; если подтверждается — нужен признак, а не переразметка.

Запуск: python -X utf8 tag_miss_audit_2026-11-11.py КОРПУС
"""
from __future__ import annotations

import json
import pathlib
import sys

DOCS = pathlib.Path(r"C:/Projects/Strata-3060Ti/docs")
sys.path.insert(0, str(DOCS))
import build_manifest as bm  # noqa: E402
import inbox_autopilot as ia  # noqa: E402


def main(argv) -> int:
    corpus_path = pathlib.Path(argv[1]) if len(argv) > 1 else pathlib.Path(
        r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session/label-corpus.json")
    corpus = json.loads(corpus_path.read_text(encoding="utf-8"))
    if not corpus:
        print("ПРОВАЛ МЕРЫ: корпус пуст")
        return 2
    root = ia.Root()
    entries = ia.iter_inbox(root)
    ia.fit_idf(entries)
    ia.classify_entries(root, entries, ia.MIN_CONFIDENCE)
    topics = {t["key"]: t for t in ia.topics_of() if t.get("key")}
    by_id = {e["id"]: e for e in entries}
    print("корпус %d; сегментов %d" % (len(corpus), len(entries)))
    for c in corpus:
        e = by_id.get(c.get("id"))
        if e is None:
            continue
        want, got = set(c.get("tags") or []), set(e.get("tags") or [])
        if want == got:
            continue
        req = (e.get("topic") or "") + "\n" + (e.get("outcome") or "")
        body = ia.wide_text(e)
        print("=== %s  раздел %s->%s  want %s  got %s  тело %d знаков"
              % (c["id"][:6], c.get("section"), e.get("section"),
                 ",".join(sorted(want)) or "—", ",".join(sorted(got)) or "—", len(body)))
        for key in sorted(want):
            t = topics.get(key)
            if not t:
                print("   %s: темы нет в словаре" % key)
                continue
            checks = [x for x in (t.get("check") or []) if x]
            in_req = [x for x in checks if bm.phrase_hit(req.lower(), x)]
            in8 = [x for x in checks if bm.phrase_hit(body[:8000].lower(), x)]
            in20 = [x for x in checks if bm.phrase_hit(body[:20000].lower(), x)]
            in_all = [x for x in checks if bm.phrase_hit(body.lower(), x)]
            print("   %s: req=%s | 8000=%s | 20000=%s | всё тело=%s"
                  % (key, ",".join(in_req) or "—", ",".join(in8) or "—",
                     ",".join(in20) or "—", ",".join(in_all) or "—"))
        for key in sorted(got - want):
            print("   лишний %s: %s" % (key, "поставлен конвейером"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
