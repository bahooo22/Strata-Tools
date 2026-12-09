#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Факты для сводки коммитов сессии: hash, дата, subject, родители, numstat.

Только чтение git. Для merge numstat пуст — это фиксируется отдельно.
"""
import json
import os
import subprocess
import sys

ROOT = r"C:\Projects\Strata-3060Ti"
SPECS = {
    "engine": ["log", "-10", "99016cf9"],
    "engine-fa": ["log", "--since=2026-11-04T00:00", "fa-mma"],
    "engine-gdn": ["log", "--since=2026-11-04T00:00", "gdn-step0"],
    "engine-sc": ["log", "--since=2026-11-04T00:00", "super-chunk"],
    "engine-b2": ["log", "--since=2026-11-04T00:00", "b2-a"],
    "engine-upstream": ["log", "-3", "upstream-patches"],
    "harness": ["log", "--since=2026-11-04T00:00", "main"],
    "llama-master": ["log", "-9", "h2d-hooks-head"],
}


def git(repo, args):
    p = subprocess.run(["git"] + args, cwd=os.path.join(ROOT, repo),
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout, p.stderr


def commit_facts(repo, h):
    rc, out, err = git(repo, ["show", "-s", "--format=%H%x09%aI%x09%P%x09%s", h])
    if rc != 0:
        raise RuntimeError("%s %s: %s" % (repo, h, err))
    full, date, parents, subject = out.rstrip("\n").split("\t", 3)
    rc, num, _ = git(repo, ["show", "--numstat", "--format=", h])
    files = ins = dele = 0
    if not parents.strip():
        pass
    for line in num.splitlines():
        parts = line.split("\t")
        if len(parts) != 3:
            continue
        a, d = parts[0], parts[1]
        if a == "-" or d == "-":
            continue
        files += 1
        ins += int(a)
        dele += int(d)
    return {"repo": repo, "hash": full, "short": full[:8], "date": date,
            "parents": parents.split() if parents.strip() else [],
            "is_merge": len(parents.split()) > 1,
            "subject": subject, "files": files, "insertions": ins, "deletions": dele}


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    result = {}
    for repo, args in SPECS.items():
        rc, out, err = git(repo, args + ["--format=%H"])
        if rc != 0:
            result[repo] = {"error": err}
            continue
        hashes = [l.strip() for l in out.splitlines() if l.strip()]
        result[repo] = [commit_facts(repo, h) for h in hashes]
    print(json.dumps(result, ensure_ascii=False, indent=1))
    out_path = sys.argv[1] if len(sys.argv) > 1 else ""
    if out_path:
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, "w", encoding="utf-8", newline="\n") as f:
            json.dump(result, f, ensure_ascii=False, indent=1)
        print("saved: %s" % out_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
