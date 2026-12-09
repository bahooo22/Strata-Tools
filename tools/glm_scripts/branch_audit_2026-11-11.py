#!/usr/bin/env python3
# Зонд исходов раскладки по всему inbox: какие ветви решили каждый сегмент и где nudge
# снял рабочий раздел. Печатает сводку по ветвям и список сегментов, где сработала
# «реплика управления», с темой и плотностью тела.
import io
import os
import sys

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ROOT = "C:/Projects/Strata-3060Ti"
sys.path.insert(0, os.path.join(ROOT, "docs"))
import inbox_autopilot as ap  # noqa: E402

root = ap.Root(os.path.join(ROOT, "docs"))
entries = ap.iter_inbox(root)
ap.fit_idf(entries)
rules = ap.load_rules(root)
secs = ap.allowed_sections(root)
tpcs = ap.topics_of()

BRANCHES = [
    ("явное указание в реплике", "явное указание"),
    ("правило", "правило"),
    ("тема реплики", "тема реплики ->"),
    ("реплика управления", "реплика управления"),
    ("плотность тела", "плотность якорей тела"),
    ("плотность подтверждена итогом", "итог сегмента называет"),
    ("плотность не отделена", "плотность якорей не отделена"),
    ("итог сегмента", "решил итог сегмента"),
    ("плотность мала", "не по плотности"),
    ("якорей мало", "по числу, но не по плотности"),
    ("доменных якорей нет", "доменных якорей нет"),
]

by_branch = {}
nudged = []
for e in entries:
    ap.classify(e, rules, secs, tpcs, ap.MIN_CONFIDENCE)
    trace = e.get("trace") or []
    branch = "иное"
    for label, needle in BRANCHES:
        if any(needle in t for t in trace):
            branch = label
            break
    by_branch.setdefault(branch, [0, 0])
    by_branch[branch][0] += 1
    if e["section"] != ap.IMPORTED_NAME:
        by_branch[branch][1] += 1
    if "реплика управления" in " ".join(trace):
        nudged.append(e)

print("сегментов %d | в рабочие разделы %d | в «ждут проверки» %d"
      % (len(entries), sum(1 for e in entries if e["section"] != ap.IMPORTED_NAME),
         sum(1 for e in entries if e["section"] == ap.IMPORTED_NAME)))
print("\nветвь решения                          всего  из них рабочий")
for label, _needle in BRANCHES + [("иное", "")]:
    tot, work = by_branch.get(label, (0, 0))
    print("%-36s %5d %10d" % (label, tot, work))

print("\nреплики управления, снявшие раздел: %d" % len(nudged))
for e in sorted(nudged, key=lambda x: -(x.get("outcome") and 1 or 0)):
    topic = (e.get("topic") or "").replace("\n", " ")[:78]
    print("  %-8s %-12s %s" % (e["id"][:6], e.get("date") or "—", topic))
