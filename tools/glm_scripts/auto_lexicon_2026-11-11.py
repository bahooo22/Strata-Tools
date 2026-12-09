#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Прототип авторасширения словаря признаков §2.5.

Словарь учится НЕ на эталонном корпусе, а на уже разложенных документах docs/<раздел>:
термины, специфичные для раздела (высокая доля в разделе против остальных), становятся
кандидатами в якоря. Пишет JSON и печатает топ; labelcheck мерит на корпусе отдельно.

Запуск: python -X utf8 auto_lexicon_2026-11-11.py
"""
from __future__ import annotations

import json
import math
import pathlib
import re
import sys
from collections import Counter

DOCS = pathlib.Path(r"C:/Projects/Strata-3060Ti/docs")
OUT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session/auto-lexicon.json")
SECTIONS = ["measurements", "issues", "upstream", "research", "reports", "scripts", "archive"]
STOP = set("""и в во не на с со а но что как это для по из к от до за или же бы ли то так
все всё уже ещё еще если когда где чем тем том того этому этот эта эти оно она они мы вы
было была были быть есть нет да уж вот только можно нужно надо через после перед между
себя свой своя свои своих который которая которые которого которой которых при этом
the and for with that this from have has was were are not but you your our its into
sha выа""".split())
TOKEN = re.compile(r"[a-zа-яё][a-zа-яё0-9_.-]{4,}", re.I)


def main() -> int:
    per_section = {}
    all_counter = Counter()
    for sec in SECTIONS:
        d = DOCS / sec
        files = sorted(p for p in d.glob("*.md") if p.is_file())[:300]
        counter = Counter()
        for p in files:
            text = p.read_text(encoding="utf-8", errors="replace").lower()
            for t in TOKEN.findall(text):
                if t in STOP:
                    continue
                counter[t] += 1
        per_section[sec] = counter
        all_counter.update(counter)
    total = sum(all_counter.values())
    lexicon = {}
    for sec in SECTIONS:
        known = per_section[sec]
        sec_total = sum(known.values()) or 1
        scored = []
        for term, n in known.items():
            if n < 20:
                continue
            p_sec = n / sec_total
            p_all = all_counter[term] / total
            if p_all <= 0:
                continue
            lift = p_sec / p_all
            if lift >= 2.0:
                scored.append((round(lift, 2), n, term))
        scored.sort(key=lambda x: (-x[0], -x[1]))
        lexicon[sec] = [t for _l, _n, t in scored[:40]]
        print("%s: %d терминов; топ: %s" % (sec, len(lexicon[sec]), ", ".join(lexicon[sec][:12])))
    OUT.write_text(json.dumps(lexicon, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("записано %s" % OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
