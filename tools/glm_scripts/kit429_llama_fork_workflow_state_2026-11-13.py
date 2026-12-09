#!/usr/bin/env python3
"""Состояние автоматики сборки в форке llama.cpp: существует ли workflow и были ли прогоны.

Зачем: цель требует сборки серверов движков в обоих форках. Релизный workflow Страты собирает оба
движка в одном дереве, и его прогоны измерены; но у форка llama.cpp есть собственный
kit-build-cuda.yml (сборка ggml-cuda по требованию), и по нему до сих пор не снят ни статус
workflow, ни факт хотя бы одного прогона. Пока это не измерено, утверждение «автоматика в обоих
форках» нечем доказать.

Коды: 0 - workflow активен и есть хотя бы один завершённый успехом прогон; 1 - workflow прочитан,
но зелёных прогонов нет (автоматика не доказана живым запуском); 2 - проверка не состоялась (нет
токена, workflow не прочитан, список прогонов не отдан).
"""
import json
import subprocess
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
REPO = "bahooo22/llama.cpp"
WFS = ["kit-build-cuda.yml"]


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


def get(url, tok):
    req = urllib.request.Request(url, headers={
        "User-Agent": "kit-llama-workflows", "Accept": "application/vnd.github+json",
        "Authorization": "token " + tok})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            raw = r.read() or b"{}"
            return r.status, (json.loads(raw) if raw.strip() else {})
    except urllib.error.HTTPError as e:
        return e.code, {"_error": e.read().decode("utf-8", "replace")[:200]}
    except Exception as e:
        return None, {"_error": repr(e)}


def main():
    tok = token()
    if not tok:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: токен не получен")
        return 2
    green = 0
    for wf_name in WFS:
        st, wf = get("%s/repos/%s/actions/workflows/%s" % (API, REPO, wf_name), tok)
        if st != 200 or not wf.get("id"):
            print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: workflow %s не прочитан (status=%s %s)"
                  % (wf_name, st, wf.get("_error", "")))
            return 2
        print("workflow %s: id=%s state=%s name=%s path=%s"
              % (wf_name, wf.get("id"), wf.get("state"), wf.get("name"), wf.get("path")))
        st, runs = get("%s/repos/%s/actions/workflows/%s/runs?per_page=10" % (API, REPO, wf_name), tok)
        if st != 200:
            print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: список прогонов не отдан (status=%s %s)"
                  % (st, runs.get("_error", "")))
            return 2
        items = runs.get("workflow_runs") or []
        print("  всего прогонов в списке=%d (total_count=%s)" % (len(items), runs.get("total_count")))
        for r in items[:10]:
            dur = ""
            if r.get("run_started_at") and r.get("updated_at"):
                dur = "start=%s" % r.get("run_started_at")
            print("  %s %s: event=%s status=%s conclusion=%s head=%s branch=%s %s"
                  % (r.get("id"), r.get("created_at"), r.get("event"), r.get("status"),
                     r.get("conclusion"), str(r.get("head_sha"))[:8], r.get("head_branch"), dur))
            if r.get("conclusion") == "success":
                green += 1
    print("ИТОГ: зелёных прогонов сборки в форке llama.cpp=%d" % green)
    return 0 if green else 1


if __name__ == "__main__":
    sys.exit(main())
