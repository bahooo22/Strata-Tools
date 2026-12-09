# -*- coding: utf-8 -*-
"""Аудит заголовков и тизеров витрины docs перед редактурой (раунд r48).

Мера детерминированная: читает `window.STRATA_DOCS` из `data.js` и сами носители `.md`
на диске, печатает только структурные признаки. Живые ругательства в отчёт не выносятся:
для подозрительных заголовков печатается длина и маска первого слова.
"""
import json
import os
import re
import sys

DOCS = "C:/Projects/Strata-3060Ti/docs"
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.abspath(__file__))
MAT_HINT = [chr(0x431) + chr(0x43B) + chr(0x44F), chr(0x43D) + chr(0x430) + chr(0x445),
            chr(0x435) + chr(0x431) + chr(0x430), chr(0x433) + chr(0x43D) + chr(0x43E) + chr(0x431) + chr(0x435)]
DIALOG = ["давай", "смотри", "подожди", "блин", "чё", "что ж", "так", "ну", "короче", "слушай"]
STAMP = ["Дата:", "Источник:", "Раздел:", "Теги:"]


def load_rows():
    raw = open(os.path.join(DOCS, "data.js"), encoding="utf-8").read()
    i = raw.index("STRATA_DOCS")
    j = raw.index("[", i)
    rows, _ = json.JSONDecoder().raw_decode(raw[j:])
    return rows


def first_content_line(text):
    lines = [l.strip() for l in text.splitlines()]
    for n, l in enumerate(lines):
        if l.startswith("# "):
            for m in range(n + 1, len(lines)):
                if lines[m]:
                    return lines[m]
            return ""
    for l in lines:
        if l:
            return l
    return ""


def h1(text):
    for l in text.splitlines():
        if l.startswith("# "):
            return l[2:].strip()
    return ""


def mask(t):
    low = t.lower()
    hit = any(st in low for st in MAT_HINT)
    first = t.split(" ")[0] if t else ""
    return hit, (str(len(first)) + " зн." if hit else first)


rows = load_rows()
recs = []
for r in rows:
    path = r.get("path") or ""
    title = (r.get("title") or "").strip()
    summ = (r.get("summary") or "").strip()
    full = None
    disk = os.path.join(DOCS, path.replace("/", os.sep))
    if os.path.isfile(disk) and path.endswith(".md"):
        try:
            full = open(disk, encoding="utf-8").read()
        except Exception as exc:
            full = "ERR " + str(exc)
    rep = first_content_line(full) if full and not full.startswith("ERR") else ""
    vulg, mfirst = mask(title)
    flags = []
    if title and title[0].islower():
        flags.append("строчная-буква-в-начале")
    if len(title) > 70:
        flags.append("длина>70")
    if vulg:
        flags.append("мат-маркер")
    if rep and (title.startswith(rep[:24]) or rep.startswith(title[:24])):
        flags.append("заголовок==первая-реплика")
    if full and h1(full) == title and title:
        flags.append("заголовок==H1")
    if any(s in summ for s in STAMP) or summ.startswith("#!"):
        flags.append("тизер==штамп")
    if not r.get("inline"):
        flags.append("тело-не-показано")
    if not flags:
        continue
    recs.append({"path": path, "kind": r.get("kind"), "lines": r.get("lines"),
                 "bytes": r.get("bytes"), "titleLen": len(title), "titleFirst": mfirst,
                 "h1Eq": "заголовок==H1" in flags, "replicaEq": "заголовок==первая-реплика" in flags,
                 "vulgar": vulg, "flags": flags, "tags": r.get("tags") or [],
                 "project": (r.get("project") or r.get("section") or "")})

by = {}
for rec in recs:
    for f in rec["flags"]:
        by[f] = by.get(f, 0) + 1
sev = sorted(recs, key=lambda x: (-(x["vulgar"] or x["replicaEq"]), -len(x["flags"]), -x["titleLen"]))
json.dump({"всегоЗаписей": len(rows), "подозрительных": len(recs), "поПризнакам": by},
          open(os.path.join(OUT, "titles-audit-r1-summary.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
json.dump(sev, open(os.path.join(OUT, "titles-audit-r1.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("записей в каталоге:", len(rows))
print("подозрительных карточек:", len(recs))
for k, v in sorted(by.items(), key=lambda kv: -kv[1]):
    print("  %-32s %d" % (k, v))
print("мат-маркеров:", sum(1 for x in recs if x["vulgar"]))
print("реплика==заголовок:", sum(1 for x in recs if x["replicaEq"]))
print("H1==заголовок:", sum(1 for x in recs if x["h1Eq"]))
print("среди них тел не показано:", sum(1 for x in recs if "тело-не-показано" in x["flags"]))
