"""Отмена прогона GitHub Actions по id.

    python -X utf8 kit499_cancel_run.py <owner/repo> <run-id>

Токен из git credential helper, не печатается. Код возврата: 0 - 202 (отмена принята),
1 - иное.
"""
from __future__ import annotations

import json
import subprocess
import sys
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


def main() -> int:
    repo, run_id = sys.argv[1], sys.argv[2]
    tok = token()
    r = urllib.request.Request(
        "https://api.github.com/repos/%s/actions/runs/%s/cancel" % (repo, run_id),
        data=b"{}", method="POST",
        headers={"User-Agent": "strata-harness/1.0",
                 "Accept": "application/vnd.github+json",
                 "Authorization": "Bearer " + tok,
                 "X-GitHub-Api-Version": "2022-11-28"})
    try:
        with urllib.request.urlopen(r, timeout=60) as resp:
            print("cancel rc=%s body=%s" % (resp.status, resp.read().decode("utf-8", "replace")[:200]))
            return 0 if resp.status == 202 else 1
    except urllib.error.HTTPError as e:
        print("cancel rc=%s body=%s" % (e.code, e.read().decode("utf-8", "replace")[:300]))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
