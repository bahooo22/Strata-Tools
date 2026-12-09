"""Читает issue #5069 (Strata) с токеном из credential helper: тело + комментарии.

    python github_kv5069_fetch.py [repo] [number]

Пишет JSON в ../2026-11-05_session/github-kv5069.json; токен не печатается.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.request

API = "https://api.github.com"
HDR = {"Accept": "application/vnd.github+json", "User-Agent": "strata-kit/1.0"}


def token() -> str:
    out = subprocess.run(["git", "credential", "fill"],
                         input="protocol=https\nhost=github.com\n\n",
                         capture_output=True, text=True, check=True).stdout
    for line in out.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    raise SystemExit("нет пароля в credential helper")


def get(url: str, tok: str):
    req = urllib.request.Request(url, headers={**HDR, "Authorization": "token " + tok})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def main() -> int:
    repo = sys.argv[1] if len(sys.argv) > 1 else "Niko1221/Strata"
    num = sys.argv[2] if len(sys.argv) > 2 else "5069"
    tok = token()
    slug = repo.replace("/", "_")
    out = {"repo": repo, "number": num}
    out["issue"] = get("%s/repos/%s/issues/%s" % (API, repo, num), tok)
    out["comments"] = get("%s/repos/%s/issues/%s/comments?per_page=100" % (API, repo, num), tok)
    try:
        out["pr"] = get("%s/repos/%s/pulls/%s" % (API, repo, num), tok)
    except Exception as exc:  # не PR
        out["pr_error"] = str(exc)
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "2026-11-05_session", "github-kv5069.json")
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    iss = out["issue"]
    print("title:", iss.get("title"))
    print("state:", iss.get("state"), "| comments:", len(out["comments"]),
          "| pr:", "yes" if "pr" in out and isinstance(out.get("pr"), dict) else out.get("pr_error", ""))
    print("body_len:", len(iss.get("body") or ""), "->", path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
