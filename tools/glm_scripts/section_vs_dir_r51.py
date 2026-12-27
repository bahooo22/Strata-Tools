# -*- coding: utf-8 -*-
"""Мера: записи data.js, у которых папка пути не совпадает с полем section.

build_manifest.py считает section как первый сегмент пути, а если сегмента нет в списке
разрезов - подставляет IMPORTED_SECTION[0]. Скрипт печатает объявленные разрезы, число
молча перелепивших записей и разбивку по папкам. Только чтение.

Вызов: python -X utf8 section_vs_dir_r51.py [ЛИМИТ_ПРИМЕРОВ]
"""
import io
import json
import re
import os
import sys
from collections import Counter

DOCS = r"C:/Projects/Strata-3060Ti/docs"


def records():
    raw = io.open(os.path.join(DOCS, "data.js"), encoding="utf-8").read()
    start = raw.index("[", raw.index("STRATA_DOCS"))
    docs, _ = json.JSONDecoder().raw_decode(raw[start:])
    return docs


def declared():
    """manifest.js пишет STRATA_SECTIONS литералом JS (ключи без кавычек) - читаем регуляркой,
    как это делает read_sections()/key_records в build_manifest.py."""
    raw = io.open(os.path.join(DOCS, "manifest.js"), encoding="utf-8").read()
    block = raw[raw.index("STRATA_SECTIONS"):]
    block = block[:block.index("];")]
    keys = re.findall(r'\{\s*key:\s*"([^"]+)"', block)
    return keys, "manifest.js:STRATA_SECTIONS"


def main():
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 12
    recs = records()
    keys, src = declared()
    print("записей в data.js:", len(recs))
    print("объявленные разрезы из %s: %s" % (src, ", ".join(keys)))
    dirs = Counter(str(r.get("path", "")).split("/")[0] for r in recs)
    print("папки путей:", dirs.most_common())
    mism = [(r.get("path"), r.get("section")) for r in recs
            if str(r.get("path", "")).split("/")[0] != r.get("section")]
    print("молча перелеплено (section != папка):", len(mism))
    print("  секция указывает на:", Counter(s for _, s in mism).most_common())
    print("  файл лежит в:", Counter(p.split("/")[0] for p, _ in mism).most_common())
    outside = [d for d in dirs if d not in keys]
    print("папок вне списка разрезов:", outside)
    for p, s in mism[:limit]:
        print("  ", p, "->", s)


if __name__ == "__main__":
    main()
