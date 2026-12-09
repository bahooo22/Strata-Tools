#!/usr/bin/env python
# Что запустил пуш в bench-3060ti клона llama.cpp: последние прогоны Actions снаружи, анонимно.
# Печатает размер входа; отсутствие сети/доступа = rc=2, а не «прогонов нет».
import json
import sys
import urllib.error
import urllib.request

REPO = sys.argv[1] if len(sys.argv) > 1 else "bahooo22/llama.cpp"
SINCE = "2026-11-13T15:04:30Z"
UA = {"User-Agent": "kit-push-cost-check", "Accept": "application/vnd.github+json"}
url = "https://api.github.com/repos/%s/actions/runs?per_page=50" % REPO
try:
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        data = json.load(r)
except (urllib.error.URLError, urllib.error.HTTPError) as exc:
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ:", exc)
    sys.exit(2)

runs = data.get("workflow_runs", [])
print("всего по API: %s, в ответе: %s" % (data.get("total_count"), len(runs)))
fresh = [x for x in runs if (x.get("created_at") or "") >= SINCE]
print("созданных после %s: %s" % (SINCE, len(fresh)))
for x in fresh:
    print("id=%s  состав=%s  событие=%s  ветка=%s  состояние=%s  запущено=%s" % (
        x.get("id"), x.get("name"), x.get("event"), x.get("head_branch"),
        x.get("status"), x.get("created_at")))
if runs:
    newest = max(runs, key=lambda x: x.get("created_at") or "")
    print("самый свежий прогон вообще: id=%s %s %s %s" % (
        newest.get("id"), newest.get("name"), newest.get("head_branch"), newest.get("created_at")))
