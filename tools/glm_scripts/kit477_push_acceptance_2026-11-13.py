#!/usr/bin/env python3
"""Приёмка пуша 371d29be: новый абзац виден по анонимной ссылке и пуш не поднял ни одного прогона.

Зачем: этот пуш - одновременно проверка требования «компиляция только по требованию» на живом
дереве main форка Strata. Если бы хоть один workflow реагировал на push, прогон появился бы в
течение минуты; поэтому окно мерится по created_at строго после времени пуша, а контроль -
поиск заведомо несуществующего id в том же списке прогонов.

Контроль обязателен: список прогонов печатается целиком (всего, первые id), иначе «ноль» мог бы
означать пустой ответ API. Различение кодов: 0 - абзац виден и прогонов нет; 1 - расходимость;
2 - проверка не состоялась (сырой ответ не прочитан, пустое тело, API отказал).
"""
import json
import subprocess
import sys
import urllib.error
import urllib.request

PUSHED_AT = "2026-11-13T17:14:36Z"
UA = "kit477-push-acceptance"
MARKS = {
    "packaging/kit/README.ru.md": ["43467376805", "запускались сами", "bench.yml.disabled"],
    "packaging/kit/README.en.md": ["43467376805", "started on their own", "bench.yml.disabled"],
}
CONTROL_ID = "00000000000"  # заведомо несуществующий id: контроль должен его НЕ найти


def die(msg):
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %s" % msg)
    raise SystemExit(2)


def raw(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception as e:
        die("raw %s не ответила: %s" % (url.split("?")[0], str(e)[:100]))


def token():
    p = subprocess.run(["git", "credential", "fill"],
                       input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        die("git credential fill отказал: %s" % p.stderr.strip()[:100])
    for line in p.stdout.splitlines():
        k, _, v = line.partition("=")
        if k.strip() == "password" and v.strip():
            return v.strip()
    die("в credential fill нет password для github.com")


def api(url, tok):
    req = urllib.request.Request(url, headers={"User-Agent": UA,
                                               "Accept": "application/vnd.github+json",
                                               "Authorization": "Bearer " + tok})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception as e:
        die("API %s не ответил: %s" % (url.split("?")[0], str(e)[:100]))


bad = 0
print("=== 1. анонимные копии нового абзаца (raw, без токена) ===")
for path, marks in MARKS.items():
    url = "https://raw.githubusercontent.com/bahooo22/Strata/main/%s" % path
    status, body = raw(url)
    if status != 200:
        print("  %s: HTTP %s" % (path, status))
        bad += 1
        continue
    if not body:
        die("%s вернула 200 с пустым телом" % path)
    hits = [(m, body.count(m)) for m in marks]
    miss = [m for m, n in hits if n == 0]
    print("  %s: байт=%d %s -> %s" % (path, len(body.encode("utf-8")),
                                      " ".join("%s=%d" % (m, n) for m, n in hits),
                                      "ок" if not miss else "НЕТ: %s" % miss))
    if miss:
        bad += 1

print("\n=== 2. прогоны, созданные после %s ===" % PUSHED_AT)
tok = token()
for repo in ("bahooo22/Strata", "bahooo22/llama.cpp"):
    data = api("https://api.github.com/repos/%s/actions/runs?per_page=30" % repo, tok)
    runs = data.get("workflow_runs", [])
    if not runs:
        die("%s: список прогонов пуст - API не отдал историю, мерить нельзя" % repo)
    fresh = [r for r in runs if (r.get("created_at") or "") > PUSHED_AT]
    newest = runs[0].get("created_at")
    ctl = sum(1 for r in runs if str(r["id"]) == CONTROL_ID)
    print("  %s: всего=%d самый_свежий_создан=%s после_пуша=%d контроль(бита=%d) -> %s"
          % (repo, data.get("total_count", 0), newest, len(fresh), ctl,
             "ок" if not fresh else "ДЕФЕКТ"))
    for r in fresh:
        print("    id=%s событие=%s workflow=%s создан=%s"
              % (r["id"], r.get("event"), (r.get("name") or "")[:44], r.get("created_at")))
    if fresh:
        bad += 1

print("\nИТОГ: расхождений=%d" % bad)
raise SystemExit(1 if bad else 0)
