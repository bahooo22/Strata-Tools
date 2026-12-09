#!/usr/bin/env python3
"""Create a PR on Niko1221/Strata from the bahooo22 fork through the REST API (no gh CLI here).
The token comes from `git credential fill` inside this script and is never printed.
Body and title are read from files so the text can be leak-checked before sending.

  python gh_pr_create_2026-11-23.py --head pr/down-sub8 --title-file T --body-file B [--base main] [--dry]
"""
import argparse
import json
import pathlib
import subprocess
import sys
import urllib.request

REPO = "Niko1221/Strata"
OWNER = "bahooo22"


def token() -> str:
    out = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                         capture_output=True, text=True, cwd=r"C:/Projects/Strata-3060Ti/engine")
    for line in out.stdout.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    raise SystemExit("no token from git credential fill")


def api(method: str, path: str, payload: dict | None, tok: str) -> dict:
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(f"https://api.github.com{path}", data=data, method=method,
                                 headers={"Accept": "application/vnd.github+json",
                                          "Authorization": f"Bearer {tok}",
                                          "User-Agent": "bahooo22-strata-pr",
                                          "X-GitHub-Api-Version": "2022-11-28"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--head", required=True)
    ap.add_argument("--title-file", required=True)
    ap.add_argument("--body-file", required=True)
    ap.add_argument("--base", default="main")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    title = pathlib.Path(a.title_file).read_text(encoding="utf-8").strip()
    body = pathlib.Path(a.body_file).read_text(encoding="utf-8")
    if a.dry:
        print("title:", title)
        print("head:", f"{OWNER}:{a.head}", "base:", a.base, "body bytes:", len(body.encode()))
        return 0
    tok = token()
    res = api("POST", f"/repos/{REPO}/pulls",
              {"title": title, "head": f"{OWNER}:{a.head}", "base": a.base, "body": body}, tok)
    print("PR", res.get("number"), res.get("html_url"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
