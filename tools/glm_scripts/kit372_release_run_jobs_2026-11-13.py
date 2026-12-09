#!/usr/bin/env python3
"""Release-прогон комплекта: до какого шага дошёл и на чём упал (аргумент - id прогона).

Логи job качать нельзя (HTTP 403 - нужны права администратора репозитория), поэтому
носитель - /actions/runs/{id}/jobs: он отдаёт имена шагов со статусами. Первый же
unesuccessful шаг отвечает, дошла ли сборка до компиляции или упала на дешёвом гейте.

Коды: 0 - причина видна по именам шагов; 1 - все шаги зелёные (тогда причина вне шагов);
2 - проверка не состоялась.
"""
import json
import subprocess
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
REPO = "bahooo22/Strata"
# Прогон задаётся аргументом: та же мера нужна и разбору предыдущих падений, и приёмке нового.
RUN = int(sys.argv[1]) if len(sys.argv) > 1 else 43415264688


def token():
    p = subprocess.run(["git", "credential", "fill"],
                       input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True, timeout=30)
    for line in p.stdout.splitlines():
        if line.startswith("password="):
            return line[len("password="):].strip()
    return None


def get(url, tok):
    req = urllib.request.Request(url, headers={
        "User-Agent": "release-run-jobs", "Accept": "application/vnd.github+json",
        "Authorization": "Bearer " + tok})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def main():
    tok = token()
    if not tok:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: токен не получен")
        return 2
    st, body = get("%s/repos/%s/actions/runs/%s/jobs" % (API, REPO, RUN), tok)
    if st != 200:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: jobs HTTP %s" % st)
        return 2
    jobs = json.loads(body).get("jobs") or []
    if not jobs:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: у прогона нет job (может, отклонён на триггере)")
        return 2
    bad_total = 0
    for j in jobs:
        print("job %s  %s  %s/%s  start=%s stop=%s  url=%s"
              % (j.get("id"), j.get("name"), j.get("status"), j.get("conclusion"),
                 j.get("started_at"), j.get("completed_at"), j.get("html_url")))
        steps = j.get("steps") or []
        print("  шагов=%d" % len(steps))
        for s in steps:
            mark = "  " if s.get("conclusion") in ("success", None) else "XX"
            if s.get("conclusion") not in ("success", None):
                bad_total += 1
            print("  %s %2s %-64s %s" % (mark, s.get("number"), (s.get("name") or "")[:64],
                                         s.get("conclusion")))
        if not steps:
            print("  (шаги не отдаются - job даже не начался; вывод job: %s)" % j.get("conclusion"))
    print("ИТОГ: непройденных шагов=%d" % bad_total)
    return 0 if bad_total else 1


if __name__ == "__main__":
    sys.exit(main())
