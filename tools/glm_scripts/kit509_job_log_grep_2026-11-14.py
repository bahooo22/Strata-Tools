"""Скачать лог job прогона Actions и напечатать строки по регулярке.

    python -X utf8 kit509_job_log_grep.py <owner/repo> <run-id> <regex> [контекст]

Логи отдаются 302 на Azure, Authorization на редиректе надо снимать. GitHub отдаёт лог
плоским текстом, группы шагов в нём помечены ##[group]; номера строк в тексте не совпадают
с номерами шагов API, поэтому выборка идёт по содержимому.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import urllib.request


def token() -> str:
    out = subprocess.run(["git", "credential", "fill"],
                         input="protocol=https\nhost=github.com\n\n",
                         capture_output=True, text=True, check=True).stdout
    for line in out.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    raise SystemExit("нет пароля в credential helper")


class NoAuthRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None:
            new.remove_header("Authorization")
        return new


def main() -> int:
    repo, run_id, pat = sys.argv[1], sys.argv[2], sys.argv[3]
    ctx = int(sys.argv[4]) if len(sys.argv) > 4 else 0
    tok = token()
    h = {"Authorization": "Bearer " + tok, "Accept": "application/vnd.github+json",
         "User-Agent": "strata-harness/1.0"}
    jobs = json.load(urllib.request.urlopen(urllib.request.Request(
        f"https://api.github.com/repos/{repo}/actions/runs/{run_id}/jobs", headers=h)))["jobs"]
    if len(jobs) != 1:
        print("ожидался один job, получено", len(jobs))
        return 2
    opener = urllib.request.build_opener(NoAuthRedirect())
    resp = opener.open(urllib.request.Request(
        f"https://api.github.com/repos/{repo}/actions/jobs/{jobs[0]['id']}/logs", headers=h), timeout=180)
    text = resp.read().decode("utf-8", "replace").lstrip("\ufeff").splitlines()
    rx = re.compile(pat)
    hits = [i for i, l in enumerate(text) if rx.search(l)]
    print(f"строк {len(text)}, совпадений {len(hits)}")
    seen = set()
    for i in hits:
        for j in range(max(0, i - ctx), min(len(text), i + ctx + 1)):
            if j not in seen:
                seen.add(j)
                print(" |", text[j])
    return 0


if __name__ == "__main__":
    sys.exit(main())
