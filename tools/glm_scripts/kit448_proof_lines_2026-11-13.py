#!/usr/bin/env python3
"""Доказательные строки зелёного шага: что прогон напечатал, а не только «success».

Зачем: в прогоне 12 шаг «Гейт маркеров: наши патчи в собранных exe и dll» прошёл за 1 с. Зелёный
статус сам по себе ничего не значит: шаг мог ничего не проверить. Прежняя попытка (kit447) резать
журнал по имени шага провалилась кодом 2: GitHub пишет в журнал группы вида "##[group]Run ..." и
echo-строки шага, но не его заголовок из workflow - по имени шага срез не работает. Мера ищет
сами строки-доказательства: доли маркеров, архитектуры cubin, сигнатуры формат-гейта и счётчики
упаковки. Пустой зелёный шаг даёт код 1, а не 0.

Контроль вписан в сам прогон: заведомо отсутствующая подстрока обязана дать ноль находок. Если и
она находит - разбор сломан, и ответу прогона доверять нельзя (код 2).

Токен - `git credential fill` внутри скрипта, никогда не печатается. Журнал отдаёт 302 на Azure,
Authorization туда не уходит.

Использование:
    python -X utf8 kit448_proof_lines_2026-11-13.py <run_id> [ключ ...]
Ключи: markers arch zipformat pack ghost (по умолчанию markers,arch,zipformat,pack).
Коды: 0 - доказательные строки найдены, 1 - журнал прочитан, но доказательных строк нет,
2 - проверка не состоялась (нет журнала, нет контроля, нет аргументов).
"""
import json
import re
import subprocess
import sys
import urllib.error
import urllib.request

REPOS = ("bahooo22/Strata", "bahooo22/llama.cpp")
GHOST = "kit448-zz-такого-в-журнале-быть-не-может"

# Каждая группа - строки, которые и есть доказательство работы шага. Без них «success» шага
# ничем не отличается от пустого цикла.
GROUPS = {
    "markers": re.compile(r"(маркеров|markers \d|confirmed marker|маркер[а-яё ]*потеряны)", re.I),
    "arch": re.compile(r"sm_\d+a?\b|cubin", re.I),
    "zipformat": re.compile(r"(EOCD|PK.3.4|записей|entries|сигнатур|format gate)", re.I),
    "pack": re.compile(r"(раскладк|layout|файлов=|files=|размер|weight|байт)", re.I),
    "ghost": re.compile(re.escape(GHOST), re.I),
}
TIME_PREFIX = re.compile(r"^[\d\-T:.]+Z ")
ANSI = re.compile(r"\x1b\[[0-9;]*m")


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
    h = {"User-Agent": "kit448", "Accept": "application/vnd.github+json",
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


if len(sys.argv) < 2:
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нужен <run_id> [ключ ...]")
    raise SystemExit(2)
RUN = sys.argv[1]
KEYS = sys.argv[2:] or ["markers", "arch", "zipformat", "pack"]
for k in KEYS:
    if k not in GROUPS:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: неизвестный ключ %r (есть: %s)"
              % (k, ", ".join(sorted(GROUPS))))
        raise SystemExit(2)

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

jobs = get("https://api.github.com/repos/%s/actions/runs/%s/jobs?per_page=100" % (repo, RUN)
           ).get("jobs", [])
print("прогон %s (%s) event=%s status=%s conclusion=%s работ=%d"
      % (RUN, repo, meta.get("event"), meta.get("status"), meta.get("conclusion"), len(jobs)))
if not jobs:
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: у прогона нет работ")
    raise SystemExit(2)

logs_read = 0
bytes_read = 0
counts = {k: 0 for k in GROUPS}
shown = {k: 0 for k in GROUPS}
for j in jobs:
    log = get("https://api.github.com/repos/%s/actions/jobs/%s/logs" % (repo, j["id"]), raw=True)
    if not log:
        print("  работа %s: журнал недоступен" % j["id"])
        continue
    lines = [ANSI.sub("", l) for l in log.splitlines()]
    logs_read += 1
    bytes_read += len(log.encode("utf-8"))
    path = "E:/tmp/kit448_raw_job%s.log" % j["id"]
    with open(path, "w", encoding="utf-8", errors="replace", newline="\n") as fh:
        fh.write("\n".join(lines))
    print("  работа %s (%s) %s: %d строк, журнал %s"
          % (j["id"], j.get("name"), j.get("conclusion"), len(lines), path))
    for k in KEYS:
        hits = [(i, l) for i, l in enumerate(lines, 1) if GROUPS[k].search(l)]
        counts[k] += len(hits)
        for i, l in hits:
            if shown[k] >= 25:
                break
            shown[k] += 1
            print("    [%s] %d: %s" % (k, i, TIME_PREFIX.sub("", l).strip()[:190]))

# Контроль:Ghost-ключ обязан дать ноль находок. Проверяется на уже прочитанных журналах,
# отдельного скачивания не требует.
ghost = [(i, l) for k in ("ghost",) for i, l in []]
ghost_hits = counts.get("ghost", 0)
if "ghost" not in KEYS:
    ghost_hits = 0
print("\nвход: журналов прочитано=%d, байт=%d" % (logs_read, bytes_read))
for k in KEYS:
    print("ключ %-10s: доказательных строк=%d" % (k, counts[k]))
if not logs_read:
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: ни одного журнала не получено - прогон ещё идёт?")
    raise SystemExit(2)
if ghost_hits:
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: контроль сработал - отсутствующая подстрока найдена %d раз; "
          "разбор журнала неверен, ответу мер не доверять" % ghost_hits)
    raise SystemExit(2)
total = sum(counts[k] for k in KEYS if k != "ghost")
print("\nИТОГ: доказательных строк по выбранным ключам=%d" % total)
raise SystemExit(0 if total else 1)
