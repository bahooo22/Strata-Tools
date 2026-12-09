"""Окна job'ов и шагов прогонов: длительность мерить по started_at/completed_at, а не на глаз.

    python kit418_job_times.py <run-id> [<run-id> ...]

Печатает для каждого job: окно, длительность в секундах, и шаги с их окнами. Токен из
git credential fill, никогда не печатается.
"""
from __future__ import annotations

import json
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone

API = "https://api.github.com"
REPOS = ("bahooo22/Strata", "bahooo22/llama.cpp")


def token() -> str:
    out = subprocess.run(["git", "credential", "fill"],
                         input="protocol=https\nhost=github.com\n\n",
                         capture_output=True, text=True, check=True).stdout
    for line in out.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    raise SystemExit("нет пароля в git credential fill")


TOK = token()


def get(path: str):
    req = urllib.request.Request(
        API + path,
        headers={"Authorization": "Bearer " + TOK,
                 "Accept": "application/vnd.github+json",
                 "User-Agent": "kit-ci-measure"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, None


def parse(ts):
    if not ts:
        return None
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def secs(a, b):
    if a is None or b is None:
        return None
    return int((b - a).total_seconds())


def fmt(ts):
    t = parse(ts)
    return t.strftime("%H:%M:%SZ") if t else "-"


def main() -> int:
    ids = [a for a in sys.argv[1:] if a.isdigit()]
    if not ids:
        print("нет id прогонов на входе - проверка не состоялась")
        return 2
    for rid in ids:
        hit = None
        for repo in REPOS:
            st, body = get("/repos/%s/actions/runs/%s" % (repo, rid))
            if st == 200:
                hit = (repo, body)
                break
        if hit is None:
            print("прогон %s не найден (st=%s) - проверка не состоялась" % (rid, st))
            return 2
        repo, r = hit
        print("run %s  %s  %s  %s  event=%s  branch=%s  %s" % (
            rid, repo.split("/")[1], r["name"][:34], r.get("conclusion"),
            r["event"], r["head_branch"], r["status"]))
        st, jobs = get("/repos/%s/actions/runs/%s/jobs" % (repo, rid))
        if st != 200:
            print("  jobs не удался st=%s - проверка не состоялась" % st)
            return 2
        for j in jobs.get("jobs", []):
            started, completed = parse(j.get("started_at")), parse(j.get("completed_at"))
            print("  job %-46s %-11s %s -> %s  %s с" % (
                str(j.get("name"))[:46], j.get("conclusion"), fmt(j.get("started_at")),
                fmt(j.get("completed_at")), str(secs(started, completed))))
            for s in j.get("steps", []):
                ss, sc = parse(s.get("started_at")), parse(s.get("completed_at"))
                print("    step %-52s %-11s %s -> %s  %s с" % (
                    str(s.get("name"))[:52], s.get("conclusion"),
                    fmt(s.get("started_at")), fmt(s.get("completed_at")),
                    str(secs(ss, sc))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
