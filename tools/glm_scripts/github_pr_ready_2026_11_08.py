"""Снять draft с двух PR: #31850 (ggml-org/llama.cpp) и #5467 (Niko1221/Strata).

Токен берётся из `git credential fill` (host=github.com) и не печатается.
REST не умеет менять draft — используется GraphQL markPullRequestReadyForReview.
"""
from __future__ import annotations

import json
import subprocess
import sys
import urllib.request

PRS = [
    ("ggml-org", "llama.cpp", 31850),
    ("Niko1221", "Strata", 5467),
]


def token() -> str:
    p = subprocess.run(
        ["git", "credential", "fill"],
        input="protocol=https\nhost=github.com\n\n",
        capture_output=True, text=True, timeout=60)
    for line in p.stdout.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    raise SystemExit("токен не получен от git credential fill (rc=%d)" % p.returncode)


def api(url: str, tok: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method="POST" if body else "GET",
                                 headers={"Authorization": f"Bearer {tok}",
                                          "Accept": "application/vnd.github+json",
                                          "Content-Type": "application/json",
                                          "User-Agent": "bahooo22-gpu-unlock"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def main() -> int:
    tok = token()
    for owner, repo, num in PRS:
        try:
            pr = api(f"https://api.github.com/repos/{owner}/{repo}/pulls/{num}", tok)
            node = pr["node_id"]
            print(f"#{num} {owner}/{repo}: draft={pr['draft']} state={pr['state']} "
                  f"head={pr['head']['sha'][:9]} mergeable={pr.get('mergeable')}")
            if pr["draft"]:
                q = {"query": "mutation($id:ID!){markPullRequestReadyForReview(input:{pullRequestId:$id})"
                              "{pullRequest{number isDraft}}}", "variables": {"id": node}}
                res = api("https://api.github.com/graphql", tok, q)
                if "errors" in res:
                    print(f"  GraphQL ошибка: {res['errors'][0].get('message')[:200]}")
                else:
                    pr2 = res["data"]["markPullRequestReadyForReview"]["pullRequest"]
                    print(f"  снят с draft: isDraft={pr2['isDraft']}")
            else:
                print("  уже не draft")
        except urllib.error.HTTPError as e:
            print(f"#{num} HTTP {e.code}: {e.read(200).decode('utf-8', 'replace')}")
        except Exception as e:
            print(f"#{num} {type(e).__name__}: {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
