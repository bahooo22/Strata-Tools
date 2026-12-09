"""Почему в двух форках dispatch отвечает 422, а в третьем форке прогон проходит сегодня.

    python -X utf8 E:/tmp/kit372_why_422.py

Токен из credential helper, не печатается. Сравнивает четыре признака репозитория:
private, fork, has_actions, has_pages и archiving/disabled-флаги, плюс дату последнего
прогона иarchived. Выводит и тело ошибки dispatch без повтора самого запроса.
"""
from __future__ import annotations

import json
import subprocess
import urllib.error
import urllib.request

REPOS = ["bahooo22/Strata", "bahooo22/llama.cpp", "bahooo22/github_desktop",
         "bahooo22/qoder-ru-localization-archive"]
KEYS = ["private", "fork", "has_issues", "has_wiki", "has_pages", "has_discussions",
        "archived", "disabled", "template_repository", "visibility", "default_branch",
        "pushed_at", "created_at", "size"]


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
        with urllib.request.urlopen(req, timeout=40) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")[:220]


def main() -> int:
    tok = token()
    for name in REPOS:
        rc, d = call(tok, "https://api.github.com/repos/%s" % name)
        if rc != 200:
            print("  %s HTTP %s" % (name, rc))
            continue
        print("== %s" % name)
        for k in KEYS:
            print("   %-20s %s" % (k, d.get(k)))
        print("   parent               %s" % ((d.get("parent") or {}).get("full_name")))
        rc, runs = call(tok, "https://api.github.com/repos/%s/actions/runs?per_page=3" % name)
        if rc == 200:
            for r in runs.get("workflow_runs", []):
                print("   run %-10s %-18s %-10s %s" % (r["run_number"], r["event"],
                                                       r["status"], r["created_at"]))
        rc, perm = call(tok, "https://api.github.com/repos/%s/actions/permissions" % name)
        print("   actions/permissions  %s" % (perm if rc == 200 else "HTTP %s" % rc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
