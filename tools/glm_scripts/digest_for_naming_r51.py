# -*- coding: utf-8 -*-
"""Дайджест для придумывания имён (раунд r51, транши контекстных имён витрины docs).

Селектор (`select_tranche_r51.py`) отдаёт только обрезанную первую реплику - ровно тот дефект, который
транш убирает, - поэтому имя пишется по содержимому карточки, а не по её заголовку. Этот дайджест
достаёт из каждой карточки то, что нужно человеку: первые заголовки `##`, первые строки после
служебной шапки и результат хода, если он помечен.

Вызов: python -X utf8 digest_for_naming_r51.py ФАЙЛ_КАНДИДАТОВ [ЛИМИТ] [ФАЙЛ_ВЫХОДА]
ФАЙЛ_КАНДИДАТОВ - выход селектора (json-массив с полями path/title/replica). Выход - текст по четыре строки на
карточку; путь карточки печатается относительно `docs/`.
"""
import json
import os
import re
import sys

DOCS = "C:/Projects/Strata-3060Ti/docs"
META = ("**Дата:**", "**Источник:**", "**Раздел:**", "**Теги:**", "**Язык:**", "<!--")


def body_view(path):
    """(заголовки ##, первые содержательные строки тела, строка итога) для одной карточки."""
    try:
        text = open(os.path.join(DOCS, path.replace("/", os.sep)), encoding="utf-8").read()
    except OSError:
        return [], "", ""
    lines = [l.rstrip("\r") for l in text.split("\n")]
    heads = [l[3:].strip() for l in lines if l.startswith("## ")][:4]
    keep, budget = [], 340
    for l in lines:
        s = l.strip()
        if not s or s.startswith("#") or s.startswith(META):
            continue
        if s.startswith("###"):
            continue
        keep.append(s)
        if sum(len(k) for k in keep) >= budget:
            break
    tail = ""
    for l in reversed(lines):
        s = l.strip()
        if len(s) > 60 and not s.startswith(META) and not s.startswith("|"):
            tail = s
            break
    return heads, " ".join(keep)[:420], tail[:220]


def main():
    src = sys.argv[1]
    top = int(sys.argv[2]) if len(sys.argv) > 2 else 40
    rows = json.load(open(src, encoding="utf-8"))[:top]
    out = []
    for n, r in enumerate(rows, 1):
        heads, lead, tail = body_view(r["path"])
        out.append("%2d | %s" % (n, r["path"]))
        out.append("   имя: %s" % r["title"])
        out.append("   заголовки: %s" % (" ; ".join(heads) if heads else "(нет вложенных)"))
        out.append("   начало: %s" % lead)
        if tail:
            out.append("   конец: %s" % tail)
    text = "\n".join(out) + "\n"
    dst = sys.argv[3] if len(sys.argv) > 3 else None
    if dst:
        with open(dst, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        print("строк %d | записей %d | %s" % (text.count("\n"), len(rows), dst))
    else:
        sys.stdout.write(text)


if __name__ == "__main__":
    main()
