#!/usr/bin/env python3
# Диапазон синка kit-all в llama.cpp: где база каждой ветки и сколько апстрима поверх.
import subprocess

TREE = r"C:\Projects\Strata-3060Ti\llama.cpp"


def git(*a):
    p = subprocess.run(["git", "-C", TREE] + list(a), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return p.returncode, p.stdout.decode("utf-8", "replace").strip(), p.stderr.decode("utf-8", "replace").strip()


rc, head, _ = git("log", "-1", "--format=%h %ad %s", "--date=short")
print("working tree HEAD  %s" % head)
rc, out, _ = git("status", "--porcelain")
print("dirty lines        %d" % len([l for l in out.splitlines() if l]))
if out:
    print(out[:800])

for br in ["kit-all", "master", "bench-3060ti"]:
    rc, tip, _ = git("log", "-1", "--format=%h %ad %s", "--date=short", br)
    rc, mb, _ = git("merge-base", br, "origin/master")
    rc, cnt_new, _ = git("rev-list", "--count", "%s..origin/master" % br)
    rc, cnt_own, _ = git("rev-list", "--count", "origin/master..%s" % br)
    print("\n  branch %-14s tip=%s" % (br, tip))
    print("      merge-base with origin/master = %s" % mb[:9])
    print("      upstream on top of branch     = %s" % cnt_new)
    print("      ours not in upstream          = %s" % cnt_own)
    if mb:
        rc, md, _ = git("log", "-1", "--format=%ad %s", "--date=short", mb)
        print("      pin commit: %s" % md[:110])

rc, out, _ = git("log", "--format=%h %ad %s", "--date=short", "kit-all..origin/master")
lines = out.splitlines()
print("\n=== kit-all..origin/master (%d)" % len(lines))
for l in lines[:20]:
    print("  " + l[:110])
if len(lines) > 20:
    print("  ... ещё %d" % (len(lines) - 20))
print("\nDONE")
