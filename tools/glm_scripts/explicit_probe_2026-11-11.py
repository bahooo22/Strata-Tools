#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Где именно срабатывает «явное указание в тексте»: в реплике человека или в ответе движка.

Решает одну развилку: если совпадение живёт в теме — это воля пользователя, и сузировать
паттерн нельзя; если в простыне ответа — это цитата чужого пути (`docs\research\...`),
и приоритет у неё быть не может. Печатает матчащее окно с 60 знаками контекста.
"""
import os
import re
import sys

ROOT = "C:/Projects/Strata-3060Ti"
sys.path.insert(0, os.path.join(ROOT, "docs"))

import inbox_autopilot as ap  # noqa: E402

IDS = ("21a252", "2dbecc", "51940d", "b4d367", "2d2433", "4a4d4f", "6bcd1f", "8ecb72")

RE_STRICT = re.compile(
    r"(?:запиши|положи|сложи|перенеси|сохрани|отнеси|помести|закинь|разложи)"
    r"[^\n]{0,40}?(?:docs[/\\])?\b"
    r"(measurements|upstream|issues|research|reports|scripts|harness|imported)\b", re.I)


def window(text, m):
    a = max(0, m.start() - 60)
    return "%s[[[»%s«]]]%s" % (text[a:m.start()], text[m.start():m.end()], text[m.end():m.end() + 60])


def main():
    root = ap.Root(os.path.join(ROOT, "docs"))
    entries = list(ap.iter_inbox(root))
    ap.fit_idf(entries)
    by_id = {e["id"][:6]: e for e in entries}
    for i in IDS:
        e = by_id.get(i)
        if e is None:
            print("%s: нет" % i)
            continue
        topic = e.get("topic") or ""
        body = ap.wide_text(e)
        print("=== %s" % i)
        for name, txt in (("тема", topic), ("тело", body)):
            m = ap.RE_EXPLICIT.search(txt)
            print("   прежний %-4s: %s" % (name, "НЕТ" if not m else window(txt, m)[:220]))
            m2 = RE_STRICT.search(txt)
            print("   строгий  %-4s: %s" % (name, "НЕТ" if not m2 else window(txt, m2)[:220]))
        print()


if __name__ == "__main__":
    main()
