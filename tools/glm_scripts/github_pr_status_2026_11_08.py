"""Состояние двух опубликованных PR: draft, mergeable, checks, коммиты. Токен не печатается."""
from __future__ import annotations

import json
import subprocess
import urllib.request

PRS = [("ggml-org", "llama.cpp", 31850), ("Niko1221", "Strata", 5467)]


def token() -> str:
    p = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True, timeout=60)
    for line in p.stdout.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    raise SystemExit("токен не получен")


def get(url: str, tok: str):
    req = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json",
        "User-Agent": "bahooo22-gpu-unlock"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def main() -> int:
    tok = token()
    for owner, repo, num in PRS:
        pr = get(f"https://api.github.com/repos/{owner}/{repo}/pulls/{num}", tok)
        print(f"#{num} {owner}/{repo}: draft={pr['draft']} state={pr['state']} "
              f"mergeable={pr.get('mergeable')} mergeable_state={pr.get('mergeable_state')} "
              f"head={pr['head']['sha'][:9]} changed_files={pr['changed_files']} "
              f"+{pr['additions']}/-{pr['deletions']}")
        print(f"  title: {pr['title'][:100]}")
        try:
            checks = get(f"https://api.github.com/repos/{owner}/{repo}/commits/{pr['head']['sha']}/check-runs", tok)
            runs = checks.get("check_runs", [])
            print(f"  check-runs: {len(runs)}")
            for c in runs[:8]:
                print(f"    {c['name'][:40]:42} {c['status']}/{c.get('conclusion')}")
        except Exception as e:
            print(f"  check-runs недоступны: {type(e).__name__}: {e}")
        try:
            st = get(f"https://api.github.com/repos/{owner}/{repo}/commits/{pr['head']['sha']}/status", tok)
            print(f"  status: state={st.get('state')} statuses={len(st.get('statuses', []))}")
        except Exception as e:
            print(f"  status недоступен: {type(e).__name__}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
