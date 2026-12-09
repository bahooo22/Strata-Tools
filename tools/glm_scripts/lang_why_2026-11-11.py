#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Разбор меры «язык»: по какому окну сегмента язык определяется так, как его разметил человек.

Мера §2.5 требует 100 % по языку, конвейер даёт 95 % (2 промаха из 40). Язык считается по
смешанной прозе `topic_text + head + блоки ответа`, то есть по человеку и модели вместе. На
русском диалоге, где модель отвечала английскими рассуждениями, такое окно честно говорит «en»,
а разметчик писал «ru» — потому что метка отвечает на вопрос «на каком языке этот документ
читать». Это разные определения, и мера их не различает.

Скрипт снимает два числа: доля совпадений метки с языком по окну человека и по окну всей прозы,
и печатает по спорным сегментам сами доли кириллицы и латиницы в каждом окне.
"""
import json
import sys
from pathlib import Path

DOCS = Path("C:/Projects/Strata-3060Ti/docs")
sys.path.insert(0, str(DOCS))
import inbox_autopilot as ap                     # noqa: E402
import parse_inbox as pi                         # noqa: E402

CORPUS = Path("E:/eXample/Documents/Source/Github/_work_with_llm/glm/"
              "2026-11-11_session/label-corpus.json")


def stat(text):
    cyr, lat = pi.cyr_lat_ratio(text or "")
    return cyr, lat, pi.detect_lang(text or "")


def main(argv):
    want_ids = set(a for a in argv if not a.startswith("--"))
    root = ap.Root()
    corpus = json.loads(CORPUS.read_text(encoding="utf-8"))
    if not corpus:
        print("корпус пуст — проверка не состоялась")
        return 2
    entries = list(ap.iter_inbox(root))
    ap.fit_idf(entries)
    by_id = {e["id"]: e for e in entries}
    hits = {"human": 0, "human+outcome": 0, "prose": 0, "wide": 0, "record": 0}
    n = 0
    wrong = []
    for c in corpus:
        e = by_id.get(c.get("id"))
        if e is None:
            print("нет сегмента %s в inbox" % c.get("id"))
            continue
        ap.classify(e, [], ap.allowed_sections(root), ap.topics_of(), ap.MIN_CONFIDENCE)
        n += 1
        # Поле `_human` (вся реплика человека) существовало только на время этого замера: окно
        # хуже текущего (87.5 % против 95 %), поэтому его отменили. Без поля строка не печатается.
        human = e.get("_human")
        outcome = ap.raw(e, "outcome")
        wide = ap.wide_text(e)
        prose = human + "\n" + ap.raw(e, "head") + "\n" + outcome + "\n" + ap.raw(e, "tail")
        want = c.get("lang")
        for name, text in (("human", human), ("human+outcome", human + "\n" + outcome),
                           ("prose", prose), ("wide", wide)):
            hits[name] += 1 if stat(text)[2] == want else 0
        hits["record"] += 1 if e.get("lang") == want else 0
        if e.get("lang") != want or stat(human)[2] != want:
            wrong.append((c, e, want, human, outcome, prose, wide))
    print("=" * 100)
    print("окно «только реплика человека»        совпало с меткой: %2d/%d = %5.1f %%"
          % (hits["human"], n, 100.0 * hits["human"] / n))
    print("окно «реплика человека + итог»        совпало с меткой: %2d/%d = %5.1f %%"
          % (hits["human+outcome"], n, 100.0 * hits["human+outcome"] / n))
    print("окно «человек + голова + итог + хвост» совпало с меткой: %2d/%d = %5.1f %%"
          % (hits["prose"], n, 100.0 * hits["prose"] / n))
    print("окно «широкое тело»                   совпало с меткой: %2d/%d = %5.1f %%"
          % (hits["wide"], n, 100.0 * hits["wide"] / n))
    print("как считает конвейер (поле lang)      совпало с меткой: %2d/%d = %5.1f %%"
          % (hits["record"], n, 100.0 * hits["record"] / n))
    print("-" * 100)
    shown = [w for w in wrong if not want_ids or w[0]["id"][:6] in want_ids]
    for c, e, want, human, outcome, prose, wide in shown:
        print("%s  метка %s | конвейер %s | байт %d" % (c["id"][:6], want, e.get("lang"),
                                                        e.get("bytes", 0)))
        print("  реплика человека: %r" % human[:180])
        for name, text in (("человек", human), ("итог", outcome), ("проза окна", prose),
                           ("широкое тело", wide)):
            cyr, lat, lang = stat(text)
            print("    %-13s кирилл %5d  лат %6d  -> %s" % (name, cyr, lat, lang))
    print("показано спорных сегментов: %d из %d" % (len(shown), len(wrong)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
