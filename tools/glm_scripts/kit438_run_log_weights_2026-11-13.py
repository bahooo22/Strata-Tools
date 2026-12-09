#!/usr/bin/env python3
"""Что именно печатал прогон про веса: все числа от 9 цифр в его журнале, дословно.

Зачем: в README-паре стоят веса 852 155 223, 516 353 248 и 463 655 536, и привязка
(`kit437_readme_number_binding_2026-11-13.py`) не нашла их ни в артефактах, ни в
журналах. Прежде чем править текст, надо видеть, какие числа прогон печатает на самом
деле - иначе правка заменит одну неподтверждённую цифру другой.

Токен - `git credential fill` внутри скрипта, не печатается. Журнал отдаётся редиректом
на Azure, туда Authorization не уходит.

Использование:
    python -X utf8 kit438_run_log_weights_2026-11-13.py [run_id ...]
Коды: 0 - числа найдены, 1 - в журнале нет ни одного числа-веса, 2 - журнал недоступен.
"""
import json
import re
import subprocess
import sys
import urllib.error
import urllib.request

RUNS = sys.argv[1:] or ["43388763285"]
RX_BIG = re.compile(r"\b\d{9,12}\b")


def token():
    p = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    for line in (p.stdout or "").splitlines():
        k, _, v = line.partition("=")
        if k.strip() == "password" and v.strip():
            return v.strip()
    return None


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


TOK = token()
if not TOK:
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет токена github")
    raise SystemExit(2)


def get(url, raw=False, tolerate=False):
    h = {"User-Agent": "kit438", "Accept": "application/vnd.github+json",
         "Authorization": "token " + TOK}
    try:
        if raw:
            opener = urllib.request.build_opener(NoRedirect)
            try:
                d = opener.open(urllib.request.Request(url, headers=h), timeout=240).read()
            except urllib.error.HTTPError as e:
                if e.code not in (301, 302, 303, 307, 308):
                    raise
                d = urllib.request.urlopen(urllib.request.Request(e.headers.get("Location")),
                                           timeout=420).read()
            return d.decode("utf-8", "replace")
        return json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=h),
                                                 timeout=90).read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if tolerate and e.code in (404, 403):
            return None
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: HTTP %s на %s" % (e.code, url.split("?")[0]))
        raise SystemExit(2)
    except Exception as e:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %s (%s)" % (url.split("?")[0], e))
        raise SystemExit(2)


total = 0
for rid in RUNS:
    repo = None
    meta = None
    for cand in ("bahooo22/Strata", "bahooo22/llama.cpp"):
        meta = get("https://api.github.com/repos/%s/actions/runs/%s" % (cand, rid), tolerate=True)
        if meta:
            repo = cand
            break
    if not meta:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: прогон %s не найден ни в одном форке" % rid)
        raise SystemExit(2)
    jobs = get("https://api.github.com/repos/%s/actions/runs/%s/jobs?per_page=20" % (repo, rid),
               ).get("jobs", [])
    print("прогон %s (%s) event=%s conclusion=%s работ=%d"
          % (rid, repo, meta.get("event"), meta.get("conclusion"), len(jobs)))
    if not jobs:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: у прогона нет работ")
        raise SystemExit(2)
    for j in jobs:
        log = get("https://api.github.com/repos/%s/actions/jobs/%s/logs" % (repo, j["id"]), raw=True)
        if log is None:
            print("  работа %s: журнал недоступен (404 - возможно, ещё идёт)" % j["id"])
            continue
        lines = log.splitlines()
        print("  работа %s (%s): %d строк, %d байт" % (j["id"], j.get("name"),
                                                       len(lines), len(log.encode("utf-8"))))
        path = "E:/tmp/kit438_raw_job%s.log" % j["id"]
        with open(path, "w", encoding="utf-8", errors="replace", newline="\n") as fh:
            fh.write(log)
        print("    сырой журнал: %s" % path)
        hits = [(i, l) for i, l in enumerate(lines, 1) if RX_BIG.search(l)]
        print("    строк с числом от 9 цифр: %d" % len(hits))
        for i, l in hits[:40]:
            print("      %d: %s" % (i, l.strip()[:170]))
        total += len(hits)

print("\nИТОГ: строк-весов во всех журналах: %d" % total)
raise SystemExit(0 if total else 1)
