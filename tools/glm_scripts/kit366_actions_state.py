"""Состояние GitHub Actions в обоих форках: включены ли, какие workflow видны, последние прогоны.

    python -X utf8 E:/tmp/kit366_actions_state.py

Токен берётся из credential helper внутри процесса и никогда не печатается.
Мера различает причины отказа: 403 с «disabled» и 404 — это разные ситуации.
"""
from __future__ import annotations

import json
import subprocess
import urllib.error
import urllib.request


def token() -> str:
    out = subprocess.run(["git", "credential", "fill"],
                         input="protocol=https\nhost=github.com\n\n",
                         capture_output=True, text=True, check=True).stdout
    for line in out.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    raise SystemExit("нет пароля в credential helper")


def call(tok: str, url: str):
    req = urllib.request.Request(url, headers={
        "User-Agent": "strata-harness/1.0",
        "Accept": "application/vnd.github+json",
        "Authorization": "Bearer " + tok,
    })
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:220]
        return e.code, body
    except Exception as e:
        return -1, "%s: %s" % (type(e).__name__, e)


def main() -> int:
    tok = token()
    for repo in ("bahooo22/Strata", "bahooo22/llama.cpp"):
        print("== %s" % repo)
        rc, data = call(tok, "https://api.github.com/repos/%s/actions/permissions" % repo)
        print("  permissions rc=%s %s" % (rc, json.dumps(data, ensure_ascii=False)[:300]))
        rc, data = call(tok, "https://api.github.com/repos/%s/actions/workflows?per_page=100" % repo)
        if rc == 200:
            print("  workflows total_count=%s" % data.get("total_count"))
            for w in data.get("workflows", []):
                print("    - %-46s state=%-10s %s" % (w["name"][:46], w["state"], w["path"].split("/")[-1]))
        else:
            print("  workflows rc=%s %s" % (rc, str(data)[:200]))
        rc, data = call(tok, "https://api.github.com/repos/%s/actions/runs?per_page=10" % repo)
        if rc == 200:
            print("  runs total_count=%s" % data.get("total_count"))
            for r in data.get("workflow_runs", [])[:10]:
                print("    #%s %-40s event=%-16s %-12s %-12s %s" % (
                    r["run_number"], (r["name"] or "")[:40], r["event"],
                    r["status"], str(r["conclusion"]), r["created_at"]))
        else:
            print("  runs rc=%s %s" % (rc, str(data)[:200]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
