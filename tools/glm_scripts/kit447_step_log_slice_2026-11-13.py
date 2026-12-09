#!/usr/bin/env python3
"""Срез журнала шага: что именно печатает зелёный шаг, а не только «success».

Зачем: в прогоне 12 шаг «Гейт маркеров: наши патчи в собранных exe и dll» прошёл за 1 с. Зелёный
статус ничего не говорит о содержимом: шаг мог ничего не проверить. Мера вытаскивает из журнала
работы строки, следующие за заголовком шага, и печатает те из них, где названы маркеры, их доли
(вида 24/24) и архитектуры cubin. Если внутри шага нет ни одной такой строки - это код 1, а не 0:
пустой зелёный шаг не должен читаться как доказательство.

Токен - `git credential fill` внутри скрипта, никогда не печатается. Журнал отдаёт 302 на Azure,
Authorization туда не уходит.

Использование:
    python -X utf8 kit447_step_log_slice_2026-11-13.py <run_id> <подстрока шага> [ещё подстроки...]
Коды: 0 - в срезе есть строки-доказательства, 1 - срез есть, но доказательных строк нет,
2 - журнал недоступен или шаг не найден (проверка не состоялась).
"""
import json
import re
import subprocess
import sys
import urllib.error
import urllib.request

REPOS = ("bahooo22/Strata", "bahooo22/llama.cpp")
# Строки, которые и есть доказательство работы гейта: доли маркеров, архитектуры cubin, отказные
# счётчики. Без них «success» шага ничем не отличается от пустого цикла.
EVIDENCE = re.compile(r"(маркер|marker|\d+\s*/\s*\d+|sm_\d+a?|cubin|missing|найдено|hits)", re.I)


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
    h = {"User-Agent": "kit447", "Accept": "application/vnd.github+json",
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
                                           timeout=600).read()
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


if len(sys.argv) < 3:
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нужно <run_id> <подстрока шага>")
    raise SystemExit(2)
RUN, NEEDLES = sys.argv[1], sys.argv[2:]

meta = None
repo = None
for cand in REPOS:
    meta = get("https://api.github.com/repos/%s/actions/runs/%s" % (cand, RUN), tolerate=True)
    if meta:
        repo = cand
        break
if not meta:
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: прогон %s не найден ни в одном форке" % RUN)
    raise SystemExit(2)

jobs = get("https://api.github.com/repos/%s/actions/runs/%s/jobs?per_page=100" % (repo, RUN)).get("jobs", [])
print("прогон %s (%s) status=%s conclusion=%s работ=%d"
      % (RUN, repo, meta.get("status"), meta.get("conclusion"), len(jobs)))

found_step = 0
evidence_lines = 0
for j in jobs:
    log = get("https://api.github.com/repos/%s/actions/jobs/%s/logs" % (repo, j["id"]), raw=True)
    if not log:
        print("  работа %s: журнал недоступен - прогон ещё идёт?" % j["id"])
        continue
    lines = log.splitlines()
    path = "E:/tmp/kit447_raw_job%s.log" % j["id"]
    with open(path, "w", encoding="utf-8", errors="replace", newline="\n") as fh:
        fh.write(log)
    print("  работа %s (%s): %d строк, журнал %s" % (j["id"], j.get("name"), len(lines), path))
    for needle in NEEDLES:
        idx = [i for i, l in enumerate(lines) if needle.lower() in l.lower()]
        if not idx:
            print("    срез %r: заголовка шага нет" % needle)
            continue
        found_step += 1
        start = idx[-1]
        # Срез до конца шага: ##[endgroup] после заголовка, но не дальше 400 строк.
        stop = min(len(lines), start + 400)
        for k in range(start + 1, stop):
            if lines[k].lstrip().startswith("##[endgroup]"):
                stop = k
                break
        seg = lines[start:stop]
        hits = [l for l in seg if EVIDENCE.search(l)]
        print("    срез %r: строк в шаге=%d доказательных=%d" % (needle, len(seg), len(hits)))
        for l in hits[:60]:
            print("      %s" % re.sub(r"^[\d\-T:.,]+Z ", "", l).strip()[:180])
        evidence_lines += len(hits)

print("\nИТОГ: срезов найдено=%d доказательных строк=%d" % (found_step, evidence_lines))
if not found_step:
    raise SystemExit(2)
raise SystemExit(0 if evidence_lines else 1)
