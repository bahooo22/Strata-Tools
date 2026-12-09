"""Статусы PR, check-runs и workflow-запусков с токеном из credential helper.

    python check_pr_actions.py [--pr repo:number ...]

Печатает для каждого PR: draft/state/mergeable, check-runs (имя, статус, заключение),
commit statuses и workflow runs по head SHA с аннотациями ошибок.
"""
from __future__ import annotations

import json
import subprocess
import sys
import urllib.request

API = "https://api.github.com"
DEFAULT = [("Niko1221/Strata", 5466), ("Niko1221/Strata", 5467),
           ("Niko1221/Strata", 5468), ("ggml-org/llama.cpp", 31850)]


def token() -> str:
    out = subprocess.run(["git", "credential", "fill"],
                         input="protocol=https\nhost=github.com\n\n",
                         capture_output=True, text=True, check=True).stdout
    for line in out.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    raise SystemExit("нет пароля в credential helper")


TOK = ""


def get(path: str):
    req = urllib.request.Request(API + path, headers={
        "Authorization": "token " + TOK, "Accept": "application/vnd.github+json",
        "User-Agent": "strata-pr-check/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def main() -> int:
    global TOK
    TOK = token()
    pairs = DEFAULT
    args = sys.argv[1:]
    if "--pr" in args:
        i = args.index("--pr")
        pairs = []
        for item in args[i + 1:]:
            repo, _, num = item.partition(":")
            pairs.append((repo, int(num)))
    for repo, num in pairs:
        print("=" * 22, "%s #%d" % (repo, num))
        pr = get("/repos/%s/pulls/%d" % (repo, num))
        sha = pr["head"]["sha"]
        print("draft=%s state=%s mergeable=%s (%s) head=%s" % (
            pr.get("draft"), pr["state"], pr.get("mergeable"), pr.get("mergeable_state"), sha[:10]))
        runs = get("/repos/%s/commits/%s/check-runs?per_page=100" % (repo, sha))
        print("check-runs:", len(runs["check_runs"]))
        for cr in runs["check_runs"]:
            print("  [%s/%s] %s" % (cr["status"], cr["conclusion"], cr["name"]))
            if cr["conclusion"] not in (None, "success", "skipped", "neutral"):
                try:
                    ann = get("/repos/%s/check-runs/%d/annotations" % (repo, cr["id"]))
                    for a in ann[:5]:
                        print("      %s:%s %s" % (a.get("path"), a.get("start_line"), a.get("message", "")[:200]))
                except Exception as e:
                    print("      аннотации: %s" % e)
        st = get("/repos/%s/commits/%s/status" % (repo, sha))
        print("commit statuses:", st.get("state"), len(st.get("statuses", [])))
        for s in st.get("statuses", [])[:10]:
            print("  %s: %s %s" % (s["context"], s["state"], (s.get("description") or "")[:80]))
        try:
            wr = get("/repos/%s/actions/runs?head_sha=%s&per_page=20" % (repo, sha))
            print("workflow runs:", wr["total_count"])
            for r in wr["workflow_runs"][:10]:
                print("  %s [%s/%s] %s" % (r["name"], r["status"], r.get("conclusion"), r["html_url"]))
        except Exception as e:
            print("workflow runs: ошибка", e)
    return 0


if __name__ == "__main__":
    sys.exit(main())
