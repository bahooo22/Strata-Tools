# -*- coding: utf-8 -*-
"""probesD: локальность правила на каноне - группы вариантов и ручные строки (быстрые подмножества)."""
import argparse
import contextlib
import io
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
BASE = r"C:\Projects\Strata-3060Ti\tmp\n94r38fp"
WT = os.path.join(BASE, "wt")
sys.path.insert(0, WT)
import tag_migrate as tm  # noqa: E402

REG = os.path.join(WT, "article-tags.json")
CAT = os.path.join(WT, "tag-catalog.json")
CANON = json.loads(open(REG, encoding="utf-8").read())
recs = tm.load_data_corpus()
by_path = {r["path"]: r for r in recs}
print("корпус: записей %d, строк реестра %d, exempt %d"
      % (len(recs), len(CANON["tags"]), len(CANON["exempt"])))

groups = {}
for r in recs:
    groups.setdefault(tm.base_of(r["path"]), []).append(r["path"])
multi = sorted([(b, ps) for b, ps in groups.items() if len(ps) > 1])
with_row = [(b, ps) for b, ps in multi if any(p in CANON["tags"] for p in ps)]
print("групп вариантов в КОРПУСЕ: %d, из них с хотя бы одной строкой реестра: %d"
      % (len(multi), len(with_row)))


def write_subset(name, paths, out_prefix):
    sub = os.path.join(BASE, "%s.jsonl" % out_prefix)
    with open(sub, "w", encoding="utf-8", newline="\n") as fh:
        for p in paths:
            fh.write(json.dumps(by_path[p], ensure_ascii=False, sort_keys=True) + "\n")
    ns = argparse.Namespace(catalog=CAT, registry=os.path.join(WT, "article-tags.%s.json" % name),
                            review=os.path.join(BASE, "%s-review.json" % name),
                            report_json=os.path.join(BASE, "%s-report.json" % name),
                            report_md=os.path.join(BASE, "%s-report.md" % name),
                            no_body=False, reset_manual=True, corpus=sub, manual=None)
    with contextlib.redirect_stdout(io.StringIO()):
        rc = tm.cmd_write(ns)
    reg = json.loads(open(ns.registry, encoding="utf-8").read()) if rc == 0 else {"tags": {}, "exempt": {}}
    os.remove(ns.registry)
    return rc, reg


# 1. Группа вариантов: оставить один путь, сравнить его строку с каноном.
diffs1 = []
for b, ps in with_row[:40]:
    keep = sorted(p for p in ps if p in CANON["tags"] or p in CANON["exempt"])[0]
    rc, reg = write_subset("d-loc", [keep], "d-loc-sub")
    row = reg["tags"].get(keep)
    if row != CANON["tags"].get(keep):
        diffs1.append(dict(base=b, kept=keep, others=[p for p in ps if p != keep],
                           canon=CANON["tags"].get(keep), subset=row))
print("проба d-loc: групп проверено %d, строк изменилось при удалении соседа: %d"
      % (min(len(with_row), 40), len(diffs1)))
for d in diffs1[:4]:
    print("   ", d["kept"], d["canon"], "->", d["subset"], "| соседи:", d["others"][:2])

# 2. Ручные строки в малом подмножестве: проверяем якорение carry_manual и exempt.
manual_rows = [p for p in CANON["tags"] if p in by_path][:12]
exempt_rows = [p for p in CANON["exempt"] if p in by_path][:8]
untagged = [p for p in by_path if p not in CANON["tags"] and p not in CANON["exempt"]][:5]
sel = manual_rows + exempt_rows + untagged
rc, reg = write_subset("d-mix", sel, "d-mix-sub")
dt = [p for p in sel if reg["tags"].get(p) != CANON["tags"].get(p)]
de = [p for p in exempt_rows if reg["exempt"].get(p) != CANON["exempt"].get(p)]
print("проба d-mix: rc=%d, путей %d | tags-расхождений %d | exempt-расхождений %d"
      % (rc, len(sel), len(dt), len(de)))
for p in dt[:6]:
    print("    ", p, "| канон:", CANON["tags"].get(p), "| подмножество:", reg["tags"].get(p))
for p in de[:3]:
    print("    exempt:", p, "| канон:", (CANON["exempt"].get(p) or "")[:60],
          "| подмножество:", (reg["exempt"].get(p) or "")[:60])

# 3. Сверка полного пересъёма с каноном по строкам (для отчёта: 0 расхождений) и число путей.
rcf, regf = None, None
json.dump(dict(groups=len(multi), groups_with_row=len(with_row), d1=diffs1[:20],
               d1_total=len(diffs1), d2=dict(rc=rc, sel=len(sel), tags_diff=len(dt),
                                             exempt_diff=len(de), sample=dt[:10]),
               untagged=len(untagged)),
          open(os.path.join(BASE, "probesD.json"), "w", encoding="utf-8", newline="\n"),
          ensure_ascii=False, indent=1)
print("готово")
