#!/usr/bin/env python3
# Точный диапазон синка: что легло поверх наших веток и сколько апстрима от точки пина.
import subprocess

ENGINES = [
    ("engine", r"C:\Projects\Strata-3060Ti\engine"),
    ("engine-kit-all", r"C:\Projects\Strata-3060Ti\engine-kit-kitall"),
    ("llama.cpp", r"C:\Projects\Strata-3060Ti\llama.cpp"),
    ("llama-master", r"C:\Projects\Strata-3060Ti\llama-master"),
]


def git(cwd, *a):
    p = subprocess.run(["git", "-C", cwd] + list(a), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return p.returncode, p.stdout.decode("utf-8", "replace").strip()


for name, tree in ENGINES:
    print("\n=== %s" % name)
    rc, head = git(tree, "log", "-1", "--format=%h %ad %s", "--date=short")
    print("  HEAD      %s" % head)
    rc, refs = git(tree, "for-each-ref", "--format=%(refname:short)", "refs/remotes")
    targets = [r for r in refs.split() if r.endswith("/main") or r.endswith("/master")]
    for ref in sorted(targets):
        rc, cnt = git(tree, "rev-list", "--count", "HEAD..%s" % ref)
        rc, behind = git(tree, "rev-list", "--count", "%s..HEAD" % ref)
        rc, tip = git(tree, "log", "-1", "--format=%h %an %ad %s", "--date=short", ref)
        print("  %-22s new=%-6s ours-ahead=%-6s tip=%s" % (ref, cnt, behind, tip[:96]))
    rc, mb = git(tree, "merge-base", "HEAD", "origin/master") if "llama" in name else (1, "")
    if rc == 0 and mb:
        rc, cnt = git(tree, "rev-list", "--count", "%s..origin/master" % mb)
        rc, md = git(tree, "log", "-1", "--format=%ad", "--date=short", mb)
        print("  pin(merge-base with origin/master) = %s (%s)  upstream since pin = %s" % (mb[:9], md, cnt))
    rc, out = git(tree, "branch", "--list", "kit-all", "main", "master", "bench-3060ti")
    print("  local branches of interest: %s" % " ".join(out.split()))

print("\n=== engine: what arrived on top of our main")
rc, out = git(ENGINES[0][1], "log", "--format=%h %an %ad %s", "--date=short", "HEAD..origin/main")
print(rc, out or "(nothing)")
print("\n=== llama.cpp: what arrived on top of our branch from origin/master tail 12")
rc, out = git(ENGINES[2][1], "log", "--format=%h %ad %s", "--date=short", "-12", "origin/master")
print(out)
print("\nDONE")
