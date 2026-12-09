#!/usr/bin/env python3
# Сколько апстримы ушли вперёд, пока мы доводим синк.
# Печатает: маскированные remote-URL, HEAD дерева, число новых апстрим-коммитов и их верхушку.
import io
import os
import re
import subprocess
import sys

TREES = [
    r"C:\Projects\Strata-3060Ti\engine",
    r"C:\Projects\Strata-3060Ti\engine-kit-kitall",
    r"C:\Projects\Strata-3060Ti\llama.cpp",
    r"C:\Projects\Strata-3060Ti\llama-master",
]


def git(cwd, *args):
    p = subprocess.run(["git", "-C", cwd] + list(args),
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")


def mask(url):
    return re.sub(r"://[^@/]*@", "://", url.strip())


def main():
    print("python=%s" % sys.version.split()[0])
    for tree in TREES:
        print("\n=== %s" % tree)
        if not os.path.isdir(tree):
            print("    MISSING DIR")
            continue
        rc, out, _ = git(tree, "rev-parse", "--is-inside-work-tree")
        if rc != 0:
            print("    NOT A GIT TREE")
            continue
        rc, head, _ = git(tree, "log", "-1", "--format=%h %ad %s", "--date=short")
        rc, br, _ = git(tree, "rev-parse", "--abbrev-ref", "HEAD")
        print("    branch=%s  head=%s" % (br.strip(), head.strip()))
        rc, remotes, _ = git(tree, "remote")
        names = [r for r in remotes.split() if r]
        for name in names:
            rc, url, _ = git(tree, "remote", "get-url", name)
            print("    remote %-10s %s" % (name, mask(url)))
        rc, fetch_err = None, None
        p = subprocess.run(["git", "-C", tree, "fetch", "--all", "--prune", "--quiet"],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=900)
        print("    fetch rc=%d %s" % (p.returncode, p.stderr.decode("utf-8", "replace").strip()[:200]))
        rc, refs, _ = git(tree, "for-each-ref", "--format=%(refname) %(objectname:short) %(committerdate:short)",
                          "refs/remotes")
        for line in refs.splitlines():
            parts = line.split()
            if len(parts) < 2:
                continue
            ref = parts[0]
            if "/HEAD" in ref:
                continue
            rc2, cnt, _ = git(tree, "rev-list", "--count", "HEAD..%s" % ref)
            cnt = cnt.strip()
            if cnt.isdigit() and int(cnt) > 0:
                date = parts[2] if len(parts) > 2 else "?"
                print("    AHEAD %-52s new=%s  tip=%s %s" % (ref, cnt, parts[1], date))
    print("\nDONE")


main()
