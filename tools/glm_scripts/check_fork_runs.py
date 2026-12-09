"""Свежие workflow-запуски в форках: что упало, где и почему.

    python check_fork_runs.py [--hours 24]

Печатает запуски bahooo22/Strata и bahooo22/llama.cpp за последние N часов:
имя, ветка, статус/заключение, ссылку; для неуспешных — job'ы и шаги с ошибкой.
"""
from __future__ import annotations

import datetime as dt
import json
import subprocess
import sys
import urllib.request

API = "https://api.github.com"
REPOS = ("bahooo22/Strata", "bahooo22/llama.cpp")


def token() -> str:
    out = subprocess.run(["git", "credential", "fill"],
                         input="protocol=https\nhost=github.com\n\n",
                         capture_output=True, text=True, check=True).stdout
    for line in out.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    raise SystemExit("нет пароля")


TOK = ""


def get(path: str):
    req = urllib.request.Request(API + path, headers={
        "Authorization": "token " + TOK, "Accept": "application/vnd.github+json",
        "User-Agent": "strata-fork-check/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def main() -> int:
    global TOK
    TOK = token()
    hours = 24
    args = sys.argv[1:]
    if "--hours" in args:
        hours = int(args[args.index("--hours") + 1])
    since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hours)
    for repo in REPOS:
        print("=" * 22, repo)
        try:
            runs = get("/repos/%s/actions/runs?per_page=50" % repo)["workflow_runs"]
        except Exception as e:
            print("  ошибка списка runs:", e)
            continue
        fresh = [r for r in runs
                 if dt.datetime.fromisoformat(r["created_at"].replace("Z", "+00:00")) >= since]
        print("  запусков за %d ч: %d" % (hours, len(fresh)))
        for r in fresh:
            print("  %s [%s/%s] %s @ %s" % (r["name"], r["status"], r.get("conclusion"),
                                           r["html_url"], r["head_branch"]))
            if r.get("conclusion") in ("failure", "cancelled", "timed_out", "action_required", "startup_failure"):
                try:
                    jobs = get("/repos/%s/actions/runs/%d/jobs" % (repo, r["id"]))["jobs"]
                    for j in jobs:
                        if j.get("conclusion") in ("failure", "cancelled", "skipped"):
                            print("     job %s: %s/%s" % (j["name"], j["status"], j.get("conclusion")))
                        bad = [s for s in j.get("steps", []) if s.get("conclusion") == "failure"]
                        for s in bad:
                            print("       шаг упал: %s" % s["name"])
                except Exception as e:
                    print("     jobs: ошибка", e)
    return 0


if __name__ == "__main__":
    sys.exit(main())
