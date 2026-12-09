#!/usr/bin/env python3
"""Длительности шагов и дерево прогона: что именно вложилось в зелёный прогон.

Зачем: приёмка ассета (#355) требует знать не только «success», но и на каком коммите собран
выложенный архив (head_sha) и сколько длился каждый шаг - иначе в README стоит слово «прогон» без
чисел, а число не с чем сверить. Прежняя мера (kit372) хардкодит прогон 43415264688 и аргумент
командной строки не читает, поэтому для другого прогона она непригодна - это отдельная мера.

Токен - `git credential fill` внутри скрипта, никогда не печатается.

Использование:
    python -X utf8 kit451_run_steps_and_sha_2026-11-13.py <run_id> [ещё id ...]
Коды: 0 - шаги и head_sha сняты; 2 - проверка не состоялась (нет ответа, нет работ).
"""
import json
import subprocess
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
REPOS = ("bahooo22/Strata", "bahooo22/llama.cpp")


def token():
    p = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    for line in (p.stdout or "").splitlines():
        k, _, v = line.partition("=")
        if k.strip() == "password" and v.strip():
            return v.strip()
    return None


TOK = token()
if not TOK:
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет токена github")
    raise SystemExit(2)


def get(url):
    h = {"User-Agent": "kit451", "Accept": "application/vnd.github+json",
         "Authorization": "token " + TOK}
    try:
        return json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=h),
                                                 timeout=90).read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: HTTP %s на %s" % (e.code, url.split("?")[0]))
        raise SystemExit(2)
    except Exception as e:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %s (%s)" % (url.split("?")[0], e))
        raise SystemExit(2)


def secs(a, b):
    from datetime import datetime
    f = "%Y-%m-%dT%H:%M:%SZ"
    return int((datetime.strptime(b[:19] + "Z", f) - datetime.strptime(a[:19] + "Z", f)).total_seconds())


if len(sys.argv) < 2:
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нужен <run_id>")
    raise SystemExit(2)

for rid in sys.argv[1:]:
    meta = repo = None
    for cand in REPOS:
        try:
            m = get("%s/repos/%s/actions/runs/%s" % (API, cand, rid))
        except SystemExit:
            raise
        if m.get("id"):
            meta, repo = m, cand
            break
    if not meta:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: прогон %s не найден" % rid)
        raise SystemExit(2)
    print("прогон %s (%s) event=%s conclusion=%s" % (rid, repo, meta.get("event"),
                                                     meta.get("conclusion")))
    print("  head_sha=%s ref=%s" % (meta.get("head_commit", {}).get("id") or meta.get("head_sha"),
                                    meta.get("head_branch")))
    print("  run started_at=%s updated=%s длительность=%d с"
          % (meta.get("run_started_at") or meta.get("created_at"), meta.get("updated_at"),
             secs(meta.get("run_started_at") or meta.get("created_at"), meta.get("updated_at"))))
    jobs_url = "%s/repos/%s/actions/runs/%s/jobs?per_page=100" % (API, repo, rid)
    jobs = get(jobs_url).get("jobs", [])
    if not jobs:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: у прогона %s нет работ" % rid)
        raise SystemExit(2)
    for j in jobs:
        print("  job %s %s %s/%s %d с" % (j["id"], (j.get("name") or "")[:38],
                                          j.get("status"), j.get("conclusion"),
                                          secs(j.get("started_at") or j.get("created_at"),
                                               j.get("completed_at") or j.get("updated_at"))))
        tot = 0
        for s in j.get("steps", []):
            if not s.get("completed_at"):
                continue
            d = secs(s["started_at"], s["completed_at"])
            tot += d
            print("    %3d %-7s %6d с  %s" % (s.get("number", 0), s.get("conclusion") or "-",
                                              d, (s.get("name") or "")[:60]))
        print("    сумма шагов=%d с" % tot)
raise SystemExit(0)
