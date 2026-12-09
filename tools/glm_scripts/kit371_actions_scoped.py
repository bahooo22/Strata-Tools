"""Ищет репозитории пользователя, где Actions реально работают, чтобы отличить
уровень аккаунта от по-репозиторного отключения.

    python -X utf8 E:/tmp/kit371_actions_scoped.py

Токен из credential helper, не печатается. Для каждого репозитория печатает enabled из
/actions/permissions и дату последнего прогона. Если в чужом репозитории прогоны свежие,
а в наших форках нет - ограничение точечное, а не по аккаунту.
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


def get(tok: str, url: str):
    req = urllib.request.Request(url, headers={
        "User-Agent": "strata-harness/1.0",
        "Accept": "application/vnd.github+json",
        "Authorization": "Bearer " + tok,
    })
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")[:160]


def main() -> int:
    tok = token()
    rc, me = get(tok, "https://api.github.com/user")
    print("логин: %s" % (me.get("login") if rc == 200 else rc))
    rc, repos = get(tok, "https://api.github.com/user/repos?per_page=100&sort=pushed")
    if rc != 200:
        print("список репозиториев rc=%s" % rc)
        return 1
    rows = []
    for r in repos[:20]:
        name = r["full_name"]
        rc, perm = get(tok, "https://api.github.com/repos/%s/actions/permissions" % name)
        enabled = perm.get("enabled") if rc == 200 else "HTTP %s" % rc
        rc, runs = get(tok, "https://api.github.com/repos/%s/actions/runs?per_page=1" % name)
        last = "-"
        if rc == 200 and runs.get("workflow_runs"):
            run = runs["workflow_runs"][0]
            last = "%s %s/%s" % (run["created_at"], run["event"], run["status"])
        rows.append((name, r.get("fork"), enabled, last))
    for name, fork, enabled, last in rows:
        print("  %-46s fork=%-5s enabled=%-6s last run: %s" % (name, fork, enabled, last))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
