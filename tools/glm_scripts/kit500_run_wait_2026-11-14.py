"""Ожидание завершения прогона Actions по id и печать итога.

    python -X utf8 kit500_run_wait.py <owner/repo> <run-id> [минут]

Токен из git credential helper, не печатается. Опрашивает статус раз в 20 с до завершения
или до истечения срока (по умолчанию 30 минут). Код возврата: 0 - success, 1 - не success,
2 - срок истёк или запрос не удался.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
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


def get(tok: str, url: str):
    r = urllib.request.Request(url, headers={
        "User-Agent": "strata-harness/1.0",
        "Accept": "application/vnd.github+json",
        "Authorization": "Bearer " + tok,
        "X-GitHub-Api-Version": "2022-11-28"})
    with urllib.request.urlopen(r, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def main() -> int:
    repo, run_id = sys.argv[1], sys.argv[2]
    limit_min = int(sys.argv[3]) if len(sys.argv) > 3 else 30
    tok = token()
    deadline = time.time() + limit_min * 60
    last = ""
    while time.time() < deadline:
        try:
            run = get(tok, "https://api.github.com/repos/%s/actions/runs/%s" % (repo, run_id))
        except urllib.error.HTTPError as e:
            print("GET rc=%s %s" % (e.code, e.read().decode("utf-8", "replace")[:200]))
            return 2
        except Exception as e:
            print("GET err %s: %s" % (type(e).__name__, e))
            return 2
        state = "%s/%s" % (run.get("status"), run.get("conclusion"))
        if state != last:
            print("status=%s conclusion=%s updated=%s" % (run.get("status"), run.get("conclusion"),
                                                          run.get("updated_at")))
            last = state
        if run.get("status") == "completed":
            print("итог: %s; html=%s" % (run.get("conclusion"), run.get("html_url")))
            return 0 if run.get("conclusion") == "success" else 1
        time.sleep(20)
    print("срок ожидания истёк, прогон ещё идёт")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
