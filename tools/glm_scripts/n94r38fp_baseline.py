# -*- coding: utf-8 -*-
"""Базовый прогон гейтов на pristine-дереве пина 1978944 (LF) + инвариант неизменности носителей."""
import hashlib
import os
import subprocess
import sys
import time

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
WT = r"C:\Projects\Strata-3060Ti\tmp\n94r38fp\wt"
LOG = r"C:\Projects\Strata-3060Ti\tmp\n94r38fp"
WATCH = ["article-tags.json", "article-tags.manual.json", "article-tags.review.json",
         "article-tags.report.json", "article-tags.report.md", "data.js", "tag-catalog.json",
         "tag_migrate.py"]


def sh(p):
    q = os.path.join(WT, p)
    if not os.path.isfile(q):
        return None
    b = open(q, "rb").read()
    return (len(b), hashlib.sha256(b).hexdigest()[:12], b.count(b"\r"))


def run(args, name):
    t0 = time.time()
    r = subprocess.run([sys.executable, "-X", "utf8"] + args, cwd=WT, capture_output=True)
    dur = time.time() - t0
    out = r.stdout.decode("utf-8", "replace")
    err = r.stderr.decode("utf-8", "replace")
    open(os.path.join(LOG, name + ".out"), "w", encoding="utf-8", newline="\n").write(out + err)
    print("### %s -> rc=%d, %.2f c, stdout %d Б" % (" ".join(args), r.returncode, dur, len(out)))
    tail = [l for l in out.splitlines() if l.strip()]
    for l in tail[:3]:
        print("   ", l[:150])
    for l in tail[-4:]:
        print("   ", l[:150])
    if err.strip():
        print("    STDERR:", err.strip()[:300])
    return r.returncode, dur, out


before = {f: sh(f) for f in WATCH}
rc, dur, out = run(["tag_migrate.py", "--check"], "b-check-full")
after = {f: sh(f) for f in WATCH}
print("носители до/после равны:", all(before[f] == after[f] for f in WATCH))
for f in WATCH:
    if before[f] != after[f]:
        print("  ИЗМЕНЁН", f, before[f], "->", after[f])
tmp_left = [d for d in os.listdir(os.environ.get("TEMP", "")) if d.startswith("tag-fp-")]
print("осевшихся tag-fp- каталогов в TEMP:", len(tmp_left))
run(["tag_migrate.py", "--check", "--no-fp"], "b-check-nofp")
run(["-m", "pytest", "tests/test_r38_audit_fixed_point.py", "-q", "-s"], "b-pytest-r38")
run(["-m", "pytest", "tests", "-q", "-s"], "b-pytest-all")
