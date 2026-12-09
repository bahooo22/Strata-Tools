# -*- coding: utf-8 -*-
"""Доводка по build_manifest.py --check: база против пина в одинаковых LF-деревьях + проба со штампом."""
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = r"C:\Projects\Strata-3060Ti\tmp\n94r38fp"
KEYS = ("документов в data.js", "data.js", "charts-data.js", "CHECK FAILED", "TAGS OK",
        "PAYLOAD OK", "боковые", "manifest.js:", "устаревших")


def run(root, env_extra=None, label=""):
    env = dict(os.environ)
    env.update(env_extra or {})
    r = subprocess.run([sys.executable, "-X", "utf8", "build_manifest.py", "--check"],
                       cwd=root, capture_output=True, env=env)
    out = r.stdout.decode("utf-8", "replace")
    err = r.stderr.decode("utf-8", "replace")
    print("### %s | cwd=%s rc=%d строк %d" % (label, os.path.basename(root), r.returncode,
                                               len([x for x in out.splitlines() if x.strip()])))
    for x in out.splitlines():
        if x.strip().startswith(KEYS):
            print("    " + x[:170])
    if err.strip():
        print("    stderr: " + err.strip()[:200])
    return out


for name in ("base", "wt"):
    p = os.path.join(ROOT, name)
    if not os.path.isfile(os.path.join(p, "build_manifest.py")):
        print("### %s: файл не найден" % name)
        continue
    print("    ../engine есть: %s" % os.path.isdir(os.path.join(ROOT, "engine")))
    run(p, label=name)

print()
run(os.path.join(ROOT, "wt"), {"SOURCE_DATE_EPOCH": "1764000000"}, label="wt + SOURCE_DATE_EPOCH")
run(os.path.join(ROOT, "base"), {"SOURCE_DATE_EPOCH": "1764000000"}, label="base + SOURCE_DATE_EPOCH")
