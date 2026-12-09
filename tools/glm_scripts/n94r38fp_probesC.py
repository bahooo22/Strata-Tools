# -*- coding: utf-8 -*-
"""probesC: исправленные конструкции трёх проб (детерминизм пересъёмки, покрытие сайдкара, локальность)."""
import argparse
import contextlib
import hashlib
import io
import json
import os
import subprocess
import sys
import time

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
BASE = r"C:\Projects\Strata-3060Ti\tmp\n94r38fp"
WT = os.path.join(BASE, "wt")
sys.path.insert(0, WT)
import tag_migrate as tm  # noqa: E402

REG = os.path.join(WT, "article-tags.json")
CAT = os.path.join(WT, "tag-catalog.json")
CANON = json.loads(open(REG, encoding="utf-8").read())
out = {}


def reshot_scratch(name, corpus=None):
    ns = argparse.Namespace(catalog=CAT, registry=os.path.join(WT, "article-tags.%s.json" % name),
                            review=os.path.join(BASE, "%s-review.json" % name),
                            report_json=os.path.join(BASE, "%s-report.json" % name),
                            report_md=os.path.join(BASE, "%s-report.md" % name),
                            no_body=False, reset_manual=True, corpus=corpus, manual=None)
    t0 = time.time()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = tm.cmd_write(ns)
    dur = time.time() - t0
    data = open(ns.registry, "rb").read() if os.path.isfile(ns.registry) else b""
    os.remove(ns.registry)
    return rc, dur, buf.getvalue(), data


# 1. Детерминизм пересъёмки без штампа (прошлая мера сравнивала сырые байты и учитывала updatedAt).
rc1, d1, log1, b1 = reshot_scratch("c-det1")
rc2, d2, log2, b2 = reshot_scratch("c-det2")
j1, j2 = json.loads(b1.decode("utf-8")), json.loads(b2.decode("utf-8"))
s1, s2 = tm.strip_stamps(j1), tm.strip_stamps(j2)
print("=== c-det: rc %d/%d, %.1f/%.1f c, сырые байты равны: %s, без штампа: %s"
      % (rc1, rc2, d1, d2, b1 == b2, s1 == s2))
print("    различающиеся верхнеуровневые поля:",
      [k for k in sorted(set(j1) | set(j2)) if j1.get(k) != j2.get(k)])
out["c-det"] = dict(rc=[rc1, rc2], sec=[round(d1, 1), round(d2, 1)], raw_equal=b1 == b2,
                    unstamped_equal=s1 == s2,
                    differing_top=[k for k in sorted(set(j1) | set(j2)) if j1.get(k) != j2.get(k)],
                    equal_to_canon=s1 == tm.strip_stamps(CANON),
                    sha=[hashlib.sha256(b1).hexdigest()[:12], hashlib.sha256(b2).hexdigest()[:12]])

# 2. Покрыт ли сайдкар needs-review: испортить боевой сайдкар рядом с реестром и вернуть.
SCP = os.path.join(WT, "article-tags.review.json")
orig = open(SCP, "rb").read()
bad = [{"path": r["path"], "reasons": [["garbage", "заведомо неверная строка probesC"]]}
       for r in json.loads(orig.decode("utf-8"))[:200]]
open(SCP, "w", encoding="utf-8", newline="\n").write(
    json.dumps(bad, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
t0 = time.time()
r = subprocess.run([sys.executable, "-X", "utf8", "tag_migrate.py", "--check"], cwd=WT,
                   capture_output=True)
txt = r.stdout.decode("utf-8", "replace")
open(os.path.join(BASE, "c-sidecar.out"), "w", encoding="utf-8", newline="\n").write(txt)
rc_sc, dur_sc = r.returncode, time.time() - t0
open(SCP, "wb").write(orig)
restored = open(SCP, "rb").read() == orig
print("=== c-sidecar: записей было %d, стало %d -> --check rc=%d (%.1f c), сайдкар восстановлен: %s"
      % (len(json.loads(orig.decode("utf-8"))), len(bad), rc_sc, dur_sc, restored))
for l in txt.splitlines():
    print("    ", l[:160])
out["c-sidecar"] = dict(before=len(json.loads(orig.decode("utf-8"))), after=len(bad),
                        rc=rc_sc, sec=round(dur_sc, 1), restored=restored,
                        verdict=[l[:150] for l in txt.splitlines() if "FP" in l or "CHECK" in l])

# 3a. Локальность правила: группа вариантов, в подмножестве оставлен один путь.
recs = tm.load_data_corpus()
by_path = {x["path"]: x for x in recs}
groups = {}
for p in CANON["tags"]:
    if p in by_path:
        groups.setdefault(tm.base_of(p), []).append(p)
multi = sorted([(b, ps) for b, ps in groups.items() if len(ps) > 1])
print("=== c-loc: групп с несколькими путями в реестре: %d" % len(multi))
changed = []
for b, ps in multi:
    keep = sorted(ps)[0]
    sub = os.path.join(BASE, "c-loc-sub.jsonl")
    with open(sub, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(by_path[keep], ensure_ascii=False, sort_keys=True) + "\n")
    rc, _d, _log, blob = reshot_scratch("c-loc", corpus=sub)
    row = json.loads(blob.decode("utf-8"))["tags"].get(keep) if blob else None
    if row != CANON["tags"][keep]:
        changed.append(dict(base=b, kept=keep, dropped=sorted(ps)[1:], canon=CANON["tags"][keep],
                            subset=row))
print("    строк, изменившихся при удалении соседа: %d из %d" % (len(changed), len(multi)))
for c in changed[:4]:
    print("      ", c["kept"], c["canon"], "->", c["subset"])
out["c-loc-subset"] = dict(groups=len(multi), changed=len(changed), sample=changed[:6])

# 3b. Тот же класс на полном корпусе: убрать ОДИН документ, сверить остальные 1003 строки.
if multi:
    b, ps = multi[0]
    drop = sorted(ps)[-1]
    full = os.path.join(BASE, "c-minusone.jsonl")
    with open(full, "w", encoding="utf-8", newline="\n") as fh:
        for x in recs:
            if x["path"] != drop:
                fh.write(json.dumps(x, ensure_ascii=False, sort_keys=True) + "\n")
    rc, dur, log, blob = reshot_scratch("c-minusone", corpus=full)
    reg = json.loads(blob.decode("utf-8"))["tags"] if blob else {}
    diffs = [(p, CANON["tags"].get(p), reg.get(p)) for p in sorted(set(CANON["tags"]) | set(reg))
             if CANON["tags"].get(p) != reg.get(p) and p != drop]
    print("=== c-minusone: убран %s (база %s), пересъёмка %.1f c rc=%d, изменённых строк (кроме убранного): %d"
          % (drop, b, dur, rc, len(diffs)))
    for p, a, c in diffs[:6]:
        print("      ", p, a, "->", c)
    out["c-minusone"] = dict(dropped=drop, base=b, rc=rc, sec=round(dur, 1),
                             changed_excluding_dropped=len(diffs), sample=diffs[:8])

with open(os.path.join(BASE, "probesC.json"), "w", encoding="utf-8", newline="\n") as fh:
    json.dump(out, fh, ensure_ascii=False, indent=1)
print("готово")
