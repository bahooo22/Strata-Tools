# -*- coding: utf-8 -*-
"""Остальные гейты на пине 1978944 (pristine LF) + контроль базы 1f94a34 (самопроверка и pytest)."""
import os
import subprocess
import sys
import tarfile
import time

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
BASE = r"C:\Projects\Strata-3060Ti\tmp\n94r38fp"
WT = os.path.join(BASE, "wt")
DOCS = r"C:\Projects\Strata-3060Ti\docs"


def run(cwd, args, name):
    t0 = time.time()
    r = subprocess.run([sys.executable, "-X", "utf8"] + args, cwd=cwd, capture_output=True)
    txt = (r.stdout.decode("utf-8", "replace") + "\n" + r.stderr.decode("utf-8", "replace")).strip()
    open(os.path.join(BASE, name + ".out"), "w", encoding="utf-8", newline="\n").write(txt + "\n")
    lines = [l for l in txt.splitlines() if l.strip()]
    print("### %-44s rc=%d %6.1f c строк %d" % (" ".join(args), r.returncode, time.time() - t0, len(lines)))
    for l in lines[-3:]:
        print("    ", l[:165])
    return r.returncode, txt


print("--- пин 1978944 ---")
for args, name in (
        (["distill_jsonl.py", "--selftest"], "p-distill-selftest"),
        (["distill_jsonl.py", "--check"], "p-distill-check"),
        (["build_manifest.py", "--check"], "p-bm-check"),
        (["build_manifest.py", "--check-budget"], "p-bm-budget"),
        (["build_manifest.py", "--privacy"], "p-bm-privacy"),
        (["build_manifest.py", "--check-links"], "p-bm-links")):
    run(WT, args, name)

# база 1f94a34: тот же набор файлов, но без слоя
bdir = os.path.join(BASE, "base")
if not os.path.isdir(bdir):
    tar = os.path.join(BASE, "pin-1f94a34.tar")
    subprocess.run(["git", "-c", "core.autocrlf=false", "-C", DOCS, "archive", "--format=tar",
                    "-o", tar, "1f94a34"], check=True)
    os.makedirs(bdir)
    with tarfile.open(tar) as a:
        a.extractall(bdir)
    print("база распакована")
print("--- база 1f94a34 (контроль) ---")
run(bdir, ["tag_migrate.py", "--selftest"], "q-base-selftest")
rc, txt = run(bdir, ["-m", "pytest", "tests", "-q", "-s"], "q-base-pytest")
tail = [l for l in txt.splitlines() if "passed" in l or "failed" in l]
print("    итог базы:", tail[-1] if tail else txt[-200:])
run(bdir, ["tag_migrate.py", "--check"], "q-base-check")
