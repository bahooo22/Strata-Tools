#!/usr/bin/env python3
"""Сколько записей data.js размечены темами: мера того, что фильтр по темам вообще на чём-то работает.

Отдельный скрипт, а не --check: расхождение нужно видеть как число ДО и ПОСЛЕ правки, иначе
«теги подтянулись» остаётся claim'ом без меры.

    python -X utf8 glm/scripts/count_tagged_docs.py [путь к data.js]
"""
import collections
import json
import os
import sys


def read_block(path, name):
    text = open(path, encoding="utf-8").read()
    marker = "window." + name + " = "
    i = text.index(marker) + len(marker)
    return json.JSONDecoder().raw_decode(text[i:])[0]


def main(argv):
    path = argv[0] if argv else os.path.join(
        "C:", os.sep, "Projects", "Strata-3060Ti", "docs", "data.js")
    if not os.path.isfile(path):
        print("CHECK FAILED: нет файла %s" % path)
        return 2
    docs = read_block(path, "STRATA_DOCS")
    if not docs:
        print("CHECK FAILED: записей 0 — проверка не состоялась")
        return 2
    by_topic = collections.Counter()
    tagged = 0
    for d in docs:
        t = d.get("topics") or []
        if t:
            tagged += 1
        for k in t:
            by_topic[k] += 1
    print("data.js: %s" % path)
    print("записей %d | с темами %d (%.1f %%)" % (len(docs), tagged, 100.0 * tagged / len(docs)))
    print("раздача тем:")
    for k, c in by_topic.most_common():
        print("  %-14s %5d" % (k, c))
    if tagged == 0:
        print("ТЕГ НЕТ НИ НА ОДНОЙ ЗАПИСИ — фильтр по темам не на чём работает")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
