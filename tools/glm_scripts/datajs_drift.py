# -*- coding: utf-8 -*-
"""Мерка A: чем именно data.js отстаёт от того, что даёт диск, без записи в канон.

Пересобирает payload теми же функциями, что и `build_manifest.main()` в режиме `--check`, и сравнивает
записи `STRATA_DOCS` по пути. Печатает: байты носителя и диска, число различающихся документов и по каким
полям расхождение (первые N примеров). Ни одного файла не пишет.

Вызов:
    python -X utf8 datajs_drift.py [--docs КАНОН_DOCS] [--show 12]
"""
import argparse
import json
import pathlib
import sys

ap = argparse.ArgumentParser()
ap.add_argument("--docs", default="C:/Projects/Strata-3060Ti/docs")
ap.add_argument("--show", type=int, default=12)
a = ap.parse_args()

sys.path.insert(0, a.docs)
import build_manifest as bm  # noqa: E402

sections, topics = bm.read_sections(), bm.read_topics()
problems = []
catalog = bm.load_tag_catalog(problems=problems)
notes = []
auto_entries = bm.auto_entries_for(notes)
docs, notes2, _, chart_records = bm.build(auto_entries=auto_entries)
notes = notes + notes2
want = bm.payload(sections, topics, docs, catalog)
have = pathlib.Path(bm.DATA).read_text(encoding="utf-8")

print("носитель: %d Б | диск даёт: %d Б | равны: %s"
      % (len(have.encode("utf-8")), len(want.encode("utf-8")), have == want))
print("замечаний сборки: %d" % len(notes))

old = {d["path"]: d for d in (bm.read_data("STRATA_DOCS") or []) if isinstance(d, dict) and d.get("path")}
new = {d["path"]: d for d in docs if isinstance(d, dict) and d.get("path")}
only_old, only_new = sorted(set(old) - set(new)), sorted(set(new) - set(old))
print("документов: в носителе %d, на диске %d | только в носителе %d | только на диске %d"
      % (len(old), len(new), len(only_old), len(only_new)))
for p in only_old[:a.show]:
    print("  только в носителе: %s" % p)
for p in only_new[:a.show]:
    print("  только на диске: %s" % p)

diff_paths, field_hits = [], {}
for p in sorted(set(old) & set(new)):
    o, n = old[p], new[p]
    keys = set(o) | set(n)
    bad = [k for k in keys if o.get(k) != n.get(k)]
    if bad:
        diff_paths.append(p)
        for k in bad:
            field_hits[k] = field_hits.get(k, 0) + 1
print("различающихся документов: %d | поля с расхождением: %s"
      % (len(diff_paths), json.dumps(field_hits, ensure_ascii=False, sort_keys=True)))
for p in diff_paths[:a.show]:
    o, n = old[p], new[p]
    bad = sorted(k for k in set(o) | set(n) if o.get(k) != n.get(k))
    print("  %s | %s" % (p, ", ".join("%s: %r -> %r" % (k, o.get(k), n.get(k)) for k in bad[:4])))

other = []
head_want = want.split("window.STRATA_DOCS")[0]
head_have = have.split("window.STRATA_DOCS")[0]
print("шапка носителя == шапка диска: %s (%d Б против %d Б)"
      % (head_want == head_have, len(head_have), len(head_want)))
if head_want != head_have:
    for i, (x, y) in enumerate(zip(head_have.splitlines(), head_want.splitlines())):
        if x != y:
            other.append((i, x[:120], y[:120]))
    for i, x, y in other[:a.show]:
        print("  строка %d носитель: %s" % (i, x))
        print("  строка %d диск:     %s" % (i, y))
print("прочих сегментов с расхождением: %d" % len(other))
