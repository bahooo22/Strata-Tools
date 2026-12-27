# -*- coding: utf-8 -*-
"""Селектор транша переименований витрины docs (раунд r51).

Мера та же, что и в r48/r49: имя карточки - усечённая первая реплика пользователя. Файл читается
с диска, потому что `title` в `data.js` уже нормализован разметчиком, а признак живёт в паре
`# H1` / блок `### **You**`:

* H1 и первая непустая строка после `### **You**` совпадают как префиксы после нормализации
  (регистр, пробелы, висячая пунктуация) - это и есть «имя = реплика»;
* короткие H1 (< 12 знаков) в класс не берутся: там совпадение случайно и имя читается как тема.

Выход - отсортированный по длине убывания дайджест: путь, имя, длина, начало реплики, заголовки
тел и summary. Имена для плана пишет человек: автоматическое усечение реплики - ровно тот дефект,
который транш и убирает.

Вызов: python -X utf8 select_tranche_r51.py [ФАЙЛ_ВЫХОДА] [ЛИМИТ] [ЗАПИСЕЙ]
"""
import json
import os
import re
import sys

DOCS = "C:/Projects/Strata-3060Ti/docs"
OUT = sys.argv[1] if len(sys.argv) > 1 else r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-13_session/plan94-r50/tranche2-replica.json"
TOP = int(sys.argv[2]) if len(sys.argv) > 2 else 40
SCAN = int(sys.argv[3]) if len(sys.argv) > 3 else 0
PUNCT = " \t.,;:!?«»\"'()[]{}–—-*`"


def norm(text):
    return re.sub(r"\s+", " ", (text or "").strip().lower()).strip(PUNCT)


def rows():
    raw = open(os.path.join(DOCS, "data.js"), encoding="utf-8").read()
    docs, _ = json.JSONDecoder().raw_decode(raw[raw.index("[", raw.index("STRATA_DOCS")):])
    return docs


def h1_and_replica(path):
    """(H1, первая реплика, заголовков в теле, summary-строка) или None, если файл не читается."""
    try:
        text = open(os.path.join(DOCS, path.replace("/", os.sep)), encoding="utf-8").read()
    except OSError:
        return None
    lines = [l.rstrip("\r") for l in text.split("\n")]
    head = next((l[2:].strip() for l in lines if l.startswith("# ")), "")
    rep = ""
    for n, l in enumerate(lines):
        if l.strip() == "### **You**":
            for m in range(n + 1, len(lines)):
                if lines[m].strip():
                    rep = lines[m].strip()
                    break
            break
    return head, rep, sum(1 for l in lines if l.startswith("## ")), text


def is_replica_name(head, rep):
    h, r = norm(head), norm(rep)
    if len(h) < 12 or not r:
        return False
    return r.startswith(h) or h.startswith(r)


def main():
    hits = []
    seen = 0
    for d in rows():
        path = d.get("path") or ""
        if not path.endswith(".md"):
            continue
        got = h1_and_replica(path)
        if not got:
            continue
        head, rep, sub, _text = got
        if not is_replica_name(head, rep):
            continue
        seen += 1
        if SCAN and seen > SCAN:
            break
        hits.append({"path": path, "title": head, "titleLen": len(head),
                     "replica": rep[:260], "subheads": sub,
                     "summary": (d.get("summary") or "")[:200],
                     "section": d.get("section") or "", "date": d.get("date") or "",
                     "tags": (d.get("tags") or [])[:6], "lines": d.get("lines"),
                     "bytes": d.get("bytes")})
    hits.sort(key=lambda x: (-x["titleLen"], x["path"]))
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(hits, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    print("класс «имя = первая реплика»: %d | длина от %d до %d | записей в носителе %d"
          % (len(hits), min((h["titleLen"] for h in hits), default=0),
             max((h["titleLen"] for h in hits), default=0),
             sum(1 for d in rows() if (d.get("path") or "").endswith(".md"))))
    print("top %d по длине записаны: %s" % (TOP, OUT))
    for h in hits[:TOP]:
        print("%3d | %s" % (h["titleLen"], h["path"]))


if __name__ == "__main__":
    main()
