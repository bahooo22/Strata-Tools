"""Что из НАШИХ правок в serve/ не попало в мерж sync-upstream.

    python sync_serve_lost.py [--repo R] [--ours 79166270] [--merge 2cf3e3dc] [--theirs 9f7d977d]

Мера: наша правка = строка, которая есть в наших serve/*, но отсутствует в версии на точке расхождения
(merge-base наших и апстрима). Потеря = такая строка, которой нет и в мерже. Строки, которые апстрим
переписал, в «наши» не попадают, поэтому в отчёт не шумят.
"""
import argparse
import re
import subprocess
import sys


def sh(args):
    r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise SystemExit("git: %s\n%s" % (" ".join(args), r.stderr[:800]))
    return r.stdout


def lines_of(repo, rev, path):
    try:
        return sh(["git", "-C", repo, "show", "%s:%s" % (rev, path)]).split("\n")
    except SystemExit:
        return []


def def_of(lines, i):
    for j in range(min(i, len(lines) - 1), -1, -1):
        m = re.match(r"^\s*(?:async\s+)?(?:def|class)\s+([A-Za-z_]\w*)", lines[j])
        if m:
            return "%s(@%d)" % (m.group(1), j + 1)
    return "<модуль>"


def norm(ln):
    return ln.strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default="C:/Projects/Strata-3060Ti/engine")
    ap.add_argument("--ours", default="79166270")
    ap.add_argument("--merge", default="2cf3e3dc")
    ap.add_argument("--theirs", default="9f7d977d")
    a = ap.parse_args()

    base = sh(["git", "-C", a.repo, "merge-base", a.ours, a.theirs]).strip().split("\n")[0]
    print("merge-base(ours, upstream) = %s" % base[:8])

    files = [f for f in sh(["git", "-C", a.repo, "diff", "--name-only", a.ours, a.merge, "--", "serve/"]).split()
             if f.endswith(".py")]
    total_ours = total_lost = 0
    for f in files:
        ours = lines_of(a.repo, a.ours, f)
        if not ours:
            print("--- %s: у нас не было (новый апстримный) - пропуск" % f)
            continue
        bset = set(norm(x) for x in lines_of(a.repo, base, f))
        mset = set(norm(x) for x in lines_of(a.repo, a.merge, f))
        mine = []                       # наши строки (появились после точки расхождения)
        lost = []
        for i, ln in enumerate(ours):
            s = norm(ln)
            if not s or s in bset:
                continue
            mine.append(s)
            if s not in mset:
                lost.append((i + 1, ln, def_of(ours, i)))
        total_ours += len(set(mine))
        total_lost += len(set(s for _, _, _ in [(x[0], x[1], x[2]) for x in lost]))
        if lost:
            print("--- %s: наших строк %d, из них НЕ в мерже %d" % (f, len(set(mine)), len(lost)))
            seen = set()
            for n, body, where in lost:
                key = norm(body)
                if key in seen:
                    continue
                seen.add(key)
                print("    ours:%-5d %-38s | %s" % (n, key[:110], where))
        else:
            print("--- %s: наши строки (%d) все на месте" % (f, len(set(mine))))
    print("\nИТОГО: наших строк по файлам %d, потеряно в мерже %d" % (total_ours, total_lost))
    return 0


if __name__ == "__main__":
    sys.exit(main())
