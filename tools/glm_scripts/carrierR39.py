# -*- coding: utf-8 -*-
"""Сверка носителя r39 с git-диалпазоном и якоря базы/канона."""
import hashlib
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

PATCH = r"C:/Projects/Strata-3060Ti/tmp/r39a/PATCH-r39-canonical.diff"
DOC = r"C:/Projects/Strata-3060Ti/docs"
BASE = r"C:\Projects\Strata-3060Ti\tmp\n94r38fp\wt\distill_jsonl.py"
CANON = r"C:\Projects\Strata-3060Ti\tmp\n94r39\wt\distill_jsonl.py"


def g(args):
    return subprocess.run(["git", "-c", "core.autocrlf=false"] + args, cwd=DOC,
                          capture_output=True).stdout


b = open(PATCH, "rb").read()
print("носитель: %d Б | sha256 %s | CR %d |LF %d" % (len(b), hashlib.sha256(b).hexdigest(), b.count(b"\r"), b.count(b"\n")))
print("хунков @@: %d" % len(re.findall(rb"^@@ ", b, re.M)))
print("--- : %s" % [l.decode()[6:] for l in b.split(b"\n") if l.startswith(b"--- ")])
print("+++ : %s" % [l.decode()[6:] for l in b.split(b"\n") if l.startswith(b"+++ ")])
gd = g(["diff", "1978944", "e5a52da"])
print("git diff 1978944..e5a52da: %d Б | побайтово равен носителю: %s" % (len(gd), gd == b))
for rng in (("1978944", "e5a52da"), ("e5a52da", "e57d028"), ("1f94a34", "e57d028"), ("1978944", "e57d028")):
    print("numstat %s -> %s" % (rng, g(["diff", "--numstat"] + list(rng)).decode().strip().replace("\n", " ; ")))
for a in ("1978944", "e5a52da", "e57d028"):
    print("лог %s -> %s" % (a, g(["log", "-1", "--format=%h | %ad | %s", "--date=format:%m-%d %H:%M", a]).decode("utf-8", "replace").strip()[:170]))

print("")
print("=== якоря базы (1978944) ===")
src = open(BASE, encoding="utf-8").read().split("\n")
for i, l in enumerate(src, 1):
    if re.search(r"def (cmd_adopt|finalize|disk_sha|catalog_files)\b", l) or "1024 \* 1024" in l or "hexdigest()[:16]" in l:
        print("%5d | %s" % (i, l.strip()[:120]))
k = next(i for i, l in enumerate(src, 1) if l.startswith("def cmd_adopt"))
print("--- тело cmd_adopt базы, строки с sha/read/LEDGER:")
for i in range(k, min(k + 90, len(src))):
    if re.search(r"sha256|hexdigest|read\(|LEDGER|jsonlFiles|diskSha|with open", src[i]):
        print("%5d | %s" % (i + 1, src[i].strip()[:130]))

print("")
print("=== якоря канона (e57d028) ===")
srcc = open(CANON, encoding="utf-8").read().split("\n")
for i, l in enumerate(srcc, 1):
    if re.search(r"def (cmd_adopt|finalize|disk_sha|catalog_files)\b", l):
        print("%5d | %s" % (i, l.strip()[:120]))
kf = next(i for i, l in enumerate(srcc, 1) if l.startswith("def finalize"))
print("finalize: открытие файла на строке %s -> %s" % (kf + 28, srcc[kf + 28][:110]))
for i, l in enumerate(srcc, 1):
    if 2670 <= i <= 2690 and l.strip():
        print("%5d | %s" % (i, l.strip()[:130]))
