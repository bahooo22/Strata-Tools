#!/usr/bin/env python3
"""Живой журнал job прогона комплекта: с тегом он идёт или только собирает.

Зачем: доказательство автоматической публикации (задача #357) стоит или не стоит ровно на одном
входе - KIT_TAG. Значение входа REST не отдаёт, но его печатают сами шаги: дешёвый гейт existence
релиза выводит «релиз <тег> найден: ассет доедет в него» либо «тега нет: прогон только собирает»,
а шаг упаковки - «тег <тег> -> версия комплекта <дата>». Если тег пуст, прогон не публикует ничего,
и ждать от него доказательства публикации бессмысленно: это нужно знать за час до конца сборки,
а не после.

Журнал job отдаётся редиректом на Azure, поэтому Authorization туда не уходит (иначе
InvalidAuthenticationInfo). Токен берётся git credential fill и не печатается.

Коды: 0 - строка про тег найдена и прочитана; 1 - прогон идёт, но ни одной строки про тег в
журнале нет (гейт ещё не дошёл); 2 - проверка не состоялась (нет токена, HTTP-ошибка, пуст журнал).
"""
import json
import re
import subprocess
import sys
import urllib.error
import urllib.request

REPO = "bahooo22/Strata"
RUN = int(sys.argv[1]) if len(sys.argv) > 1 else 43444961732
PATTERNS = [
    ("дешёвый гейт: релиз найден", re.compile(r"найден: ассет доедет")),
    ("дешёвый гейт: тега нет", re.compile(r"тега нет: прогон только собирает")),
    ("упаковка: тег -> версия", re.compile(r"-> версия комплекта")),
    ("публикация: rc gh release upload", re.compile(r"rc\(gh release upload\)")),
    ("публикация: тег не задан", re.compile(r"Тег релиза не задан")),
]


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def token():
    p = subprocess.run(["git", "credential", "fill"],
                       input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=30)
    for line in (p.stdout or "").splitlines():
        k, _, v = line.partition("=")
        if k.strip() == "password" and v.strip():
            return v.strip()
    return None


def get(url, tok, raw=False):
    h = {"User-Agent": "kit-run12-tag", "Accept": "application/vnd.github+json"}
    if tok:
        h["Authorization"] = "token " + tok
    try:
        opener = urllib.request.build_opener(NoRedirect)
        try:
            resp = opener.open(urllib.request.Request(url, headers=h), timeout=180)
            data = resp.read()
        except urllib.error.HTTPError as e:
            if e.code not in (301, 302, 303, 307, 308):
                raise
            loc = e.headers.get("Location")
            if not loc:
                raise
            data = urllib.request.urlopen(urllib.request.Request(loc), timeout=300).read()
        return data.decode("utf-8", "replace") if raw else json.loads(data.decode("utf-8"))
    except urllib.error.HTTPError as e:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: HTTP %s на %s" % (e.code, url.split("?")[0]))
        raise SystemExit(2)
    except Exception as e:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %s (%s)" % (url.split("?")[0], e))
        raise SystemExit(2)


tok = token()
if not tok:
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: git credential fill не вернул пароль для github.com")
    raise SystemExit(2)

run = get("https://api.github.com/repos/%s/actions/runs/%s" % (REPO, RUN), tok)
print("прогон %s: event=%s status=%s conclusion=%s head=%s branch=%s"
      % (run.get("id"), run.get("event"), run.get("status"), run.get("conclusion"),
         str(run.get("head_sha"))[:8], run.get("head_branch")))
jobs = get("https://api.github.com/repos/%s/actions/runs/%s/jobs?per_page=20" % (REPO, RUN),
           tok).get("jobs", [])
if not jobs:
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: у прогона нет jobs")
    raise SystemExit(2)
job = jobs[0]
done = [s for s in (job.get("steps") or []) if s.get("conclusion") == "success"]
print("job %s: %s %s, шагов зелёных=%d из %d"
      % (job.get("id"), job.get("name"), job.get("status"), len(done),
         len(job.get("steps") or [])))

log = get("https://api.github.com/repos/%s/actions/jobs/%s/logs" % (REPO, job["id"]), tok, raw=True)
if not log.strip():
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: журнал пуст")
    raise SystemExit(2)
RAW = "E:/tmp/ev_raw_run%s_job%s.log" % (RUN, job["id"])
with open(RAW, "w", encoding="utf-8", errors="replace", newline="\n") as fh:
    fh.write(log)
print("журнал: %d строк, %d байт -> %s"
      % (log.count("\n") + 1, len(log.encode("utf-8")), RAW))

lines = log.splitlines()
hits_total = 0
for label, rx in PATTERNS:
    hits = [l for l in lines if rx.search(l)]
    print("-- %s: строк=%d" % (label, len(hits)))
    for l in hits[:3]:
        print("   %s" % l.strip()[:180])
    hits_total += len(hits)

if hits_total == 0:
    print("ИТОГ: ни одной строки про тег - гейт ещё не дошёл, публикации ждать рано")
    raise SystemExit(1)
print("ИТОГ: отношение прогона к публикации прочитано из журнала")
raise SystemExit(0)
