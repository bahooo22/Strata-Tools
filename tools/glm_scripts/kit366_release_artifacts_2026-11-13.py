#!/usr/bin/env python3
"""Инвентарь артефактов релизных прогонов: где уже лежит архив комплекта.

Зачем: решение «публиковать сейчас или ждать прогон» зависит от того, есть ли живой
артефакт с gpu-infer-kit-*.zip и на каком коммите он собран. Мера печатает для каждого
релизного прогона head_sha, вердикт, номер прогона и список артефактов с размерами,
а также имя архива внутри артефакта комплекта - без скачивания содержимого (head-запрос
к archive_download_url не работает, поэтому размер берётся из size_in_bytes).

Использование: python -X utf8 kit366_release_artifacts_2026-11-13.py [run_id ...]
Без аргументов: все прогоны kit-release.yml (первые 30).
Коды: 0 - инвентарь снят, 2 - инвентарь не состоялся (нет токена, сети, пустой вход).
"""
import json
import subprocess
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
REPO = "bahooo22/Strata"
WORKFLOW = "kit-release.yml"


def die(msg):
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %s" % msg)
    raise SystemExit(2)


def token():
    p = subprocess.run(["git", "credential", "fill"],
                       input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True, timeout=30)
    for line in (p.stdout or "").splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1].strip()
    die("токен не получен")


def req(url, tok):
    r = urllib.request.Request(url, headers={"User-Agent": "kit-artifacts",
                                             "Authorization": "Bearer " + tok,
                                             "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(r, timeout=120) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        die("HTTP %s на %s" % (e.code, url[:100]))
    except Exception as e:
        die("сетевой сбой: %r" % (e,))


tok = token()
if len(sys.argv) > 1:
    runs = [req("%s/repos/%s/actions/runs/%s" % (API, REPO, rid), tok) for rid in sys.argv[1:]]
else:
    d = req("%s/repos/%s/actions/workflows/%s/runs?per_page=30" % (API, REPO, WORKFLOW), tok)
    runs = d.get("workflow_runs") or []
if not runs:
    die("список прогонов пуст")

total_archives = 0
for r in runs:
    arts = req(r["artifacts_url"] + "?per_page=100", tok).get("artifacts") or []
    mb = lambda b: "%.1f МиБ" % (b / 1048576.0)
    print("run=%s num=%s %s/%s sha=%s start=%s артефактов=%d" %
          (r["id"], r.get("run_number"), r["status"], r.get("conclusion"),
           r["head_sha"][:9], r["created_at"], len(arts)))
    for a in arts:
        print("   %-28s %10s state=%-9s expired=%s id=%s" %
              (a["name"], mb(a.get("size_in_bytes") or 0), a.get("state"),
               a.get("expired"), a["id"]))
        if a.get("size_in_bytes", 0) > 100 * 1048576:
            total_archives += 1
print("ИТОГ: прогонов=%d артефактов-кандидатов на комплект (>100 МиБ)=%d"
      % (len(runs), total_archives))
raise SystemExit(0)
