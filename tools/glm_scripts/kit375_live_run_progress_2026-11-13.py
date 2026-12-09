#!/usr/bin/env python3
"""Промежуточный срез live-прогона 43422717479: какие шаги идут и сколько живут.

Логи job недоступны (403), а статусы шагов отдаются и на незавершённом прогоне - это
единственный носитель, по которому видно, что сборка идёт, а не висит на дешёвом гейте.
Заодно снимается длительность шага компиляции: по ней можно свериться с мерой 101 мин
у прогона 6 и предсказать окончание.

Коды: 0 - срез снят; 2 - проверка не состоялась.
"""
import datetime
import json
import subprocess
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
REPO = "bahooo22/Strata"
RUN = 43422717479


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
        "User-Agent": "live-run-progress", "Accept": "application/vnd.github+json",
        "Authorization": "Bearer " + tok})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


FMT = "%Y-%m-%dT%H:%M:%SZ"


def dur(a, b):
    if not a or not b:
        return "-"
    return "%d мин %02d с" % divmod(int((datetime.datetime.strptime(b, FMT)
                                         - datetime.datetime.strptime(a, FMT)).total_seconds()), 60)



def main():
    tok = token()
    if not tok:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: токен не получен")
        return 2
    st, body = get("%s/repos/%s/actions/runs/%s" % (API, REPO, RUN), tok)
    if st != 200:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: run HTTP %s" % st)
        return 2
    r = json.loads(body)
    # У идущего прогона updated_at отстаёт на десятки минут (замер 13.11: 12:19:18Z при
    # работающем шаге 10), поэтому для in_progress берётся текущее время, а не updated_at.
    live = r.get("status") == "in_progress"
    since = dur(r.get("run_started_at"),
                datetime.datetime.now(datetime.timezone.utc).strftime(FMT) if live else r.get("updated_at"))
    print("прогон num=%s sha=%s %s/%s  start=%s  updated=%s  %s: %s"
          % (r.get("run_number"), (r.get("head_sha") or "")[:9], r.get("status"),
             r.get("conclusion") or "-", r.get("run_started_at"), r.get("updated_at"),
             "от старта к сейчас" if live else "длительность", since))

    st, body = get("%s/repos/%s/actions/runs/%s/jobs" % (API, REPO, RUN), tok)
    if st != 200:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: jobs HTTP %s" % st)
        return 2
    jobs = json.loads(body).get("jobs") or []
    if not jobs:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: job нет")
        return 2
    for j in jobs:
        print("job %s %s %s/%s  жил %s" % (j.get("id"), j.get("name"), j.get("status"),
                                           j.get("conclusion") or "-",
                                           dur(j.get("started_at"), j.get("completed_at"))))
        for s in j.get("steps") or []:
            print("   %2s %-12s %-64s %s" % (s.get("number"), s.get("status"),
                                             (s.get("name") or "")[:64], s.get("conclusion") or "-"))
    st, body = get("%s/repos/%s/actions/runs/%s/artifacts?per_page=100" % (API, REPO, RUN), tok)
    if st != 200:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: artifacts HTTP %s" % st)
        return 2
    arts = json.loads(body).get("artifacts") or []
    print("артефактов=%d" % len(arts))
    for a in arts:
        print("   %-32s %10d байт  expired=%s" % (a["name"], a["size_in_bytes"], a["expired"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
