# -*- coding: utf-8 -*-
"""Применение носителя r39 к чистой базе 1978944 и сверка блобов с коммитами."""
import hashlib
import os
import shutil
import subprocess
import sys
import tarfile

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

DOC = r"C:/Projects/Strata-3060Ti/docs"
PATCH = r"C:/Projects/Strata-3060Ti/tmp/r39a/PATCH-r39-canonical.diff"
WT = r"C:\Projects\Strata-3060Ti\tmp\n94r39\wt"
DEST = r"C:\Projects\Strata-3060Ti\tmp\n94r39\base2"
PY = sys.executable


def g(args, cwd=None):
    return subprocess.run(["git", "-c", "core.autocrlf=false"] + args, cwd=cwd or DOC,
                          capture_output=True)


def sha(b):
    return hashlib.sha256(b).hexdigest()[:12]


shutil.rmtree(DEST, ignore_errors=True)
os.makedirs(DEST, exist_ok=True)
ar = subprocess.run(["git", "-c", "core.autocrlf=false", "archive", "--format=tar", "1978944"],
                    cwd=DOC, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
with open(os.path.join(DEST, "_a.tar"), "wb") as fh:
    fh.write(ar.stdout)
with tarfile.open(os.path.join(DEST, "_a.tar")) as tf:
    tf.extractall(DEST)
os.remove(os.path.join(DEST, "_a.tar"))
n = sum(len(f) for _, _, f in os.walk(DEST))
print("чистая база 1978944: rc=%d | архив %d Б | файлов распаковано %d" % (ar.returncode, len(ar.stdout), n))

rc = g(["apply", "--check", "-p1", PATCH], cwd=DEST).returncode
print("git apply --check (без флагов, cwd=база): rc=%d" % rc)
print(g(["apply", "--check", "-p1", "--stat", PATCH], cwd=DEST).stdout.decode("utf-8", "replace").strip()[:400])
rc2 = g(["apply", "-p1", PATCH], cwd=DEST).returncode
print("git apply -p1: rc=%d" % rc2)

for rel in ("distill_jsonl.py", "tests/test_r39_adopt_disksha.py"):
    applied = open(os.path.join(DEST, rel.replace("/", os.sep)), "rb").read()
    blob = g(["show", "e5a52da:" + rel]).stdout
    canon = open(os.path.join(WT, rel.replace("/", os.sep)), "rb").read()
    print("%-34s | применено %d Б %s | e5a52da %d Б %s | равны: %s | канон wt %d Б %s | wt==e5a52da: %s"
          % (rel, len(applied), sha(applied), len(blob), sha(blob), applied == blob,
             len(canon), sha(canon), canon == blob))
head = open(os.path.join(WT, "distill_jsonl.py"), "rb").read()
print("канон HEAD e57d028 vs e5a52da по distill_jsonl.py: равны %s"
      % (head == g(["show", "e5a52da:distill_jsonl.py"]).stdout))
for rel in ("meta/distill-ledger-2026-12-03.files.json",):
    a = g(["show", "e5a52da:" + rel]).stdout
    b = g(["show", "e57d028:" + rel]).stdout
    w = open(os.path.join(WT, rel.replace("/", os.sep)), "rb").read()
    print("%s | e5a52da %d %s | e57d028 %d %s | wt %d %s | wt==HEAD: %s"
          % (rel, len(a), sha(a), len(b), sha(b), len(w), sha(w), w == b))
    x, y = a.split(b"\n"), b.split(b"\n")
    d = [(i, p.decode("utf-8", "replace")[:130], q.decode("utf-8", "replace")[:130])
         for i, (p, q) in enumerate(zip(x, y), 1) if p != q]
    print("строк e5a52da %d | e57d028 %d | различающиеся (№, было, стало): %s"
          % (len(x), len(y), d[:4]))
