#!/usr/bin/env python3
"""Мерка: какие события запускали compile-прогоны и где сейчас live-прогон.

Зачем: в kit-release.yml объявлен триггер release. Если бы он сработал на создание
релиза kit-2026-11-13, ассет появился бы сам - и publishing из артефакта был бы лишней
ручной операцией. Поле event у каждого прогона отвечает на это первичником, а не
домыслом. Заодно снимается статус и run_number live-прогона.

Коды: 0 - данные сняты; 2 - проверка не состоялась (нет токена/сети/пустой список).
"""
import json
import subprocess
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
REPO = "bahooo22/Strata"
LIVE = 43422717479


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
        "User-Agent": "run-events", "Accept": "application/vnd.github+json",
        "Authorization": "Bearer " + tok})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def brief(r):
    return ("num=%-3s id=%s event=%-16s status=%-10s concl=%-9s start=%s branch=%s sha=%s dur=%s"
            % (r.get("run_number"), r.get("id"), r.get("event"), r.get("status"),
               r.get("conclusion") or "-", r.get("run_started_at") or r.get("created_at"),
               r.get("head_branch"), (r.get("head_sha") or "")[:9],
               (lambda: "-" if r.get("status") != "completed" else "%s мин" % round(
                   (__import__("datetime").datetime.strptime(
                       r["updated_at"], "%Y-%m-%dT%H:%M:%SZ")
                    - __import__("datetime").datetime.strptime(
                       r["run_started_at"], "%Y-%m-%dT%H:%M:%SZ")).total_seconds() / 60))()))


def main():
    tok = token()
    if not tok:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: токен не получен")
        return 2
    for wf in ("kit-release.yml", "kit-build.yml"):
        st, body = get("%s/repos/%s/actions/workflows/%s/runs?per_page=15" % (API, REPO, wf), tok)
        if st != 200:
            print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %s HTTP %s" % (wf, st))
            return 2
        data = json.loads(body)
        runs = data.get("workflow_runs") or []
        print("== %s: всего прогонов=%s, здесь=%d" % (wf, data.get("total_count"), len(runs)))
        for r in runs:
            print("   " + brief(r))
        evs = sorted({r.get("event") for r in runs})
        print("   события: %s" % ", ".join(str(e) for e in evs))
        if not any(r.get("event") == "release" for r in runs):
            print("   вывод: ни один прогон не запущен событием release")
    st, body = get("%s/repos/%s/actions/runs/%s" % (API, REPO, LIVE), tok)
    if st == 200:
        print("== live: " + brief(json.loads(body)))
    else:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: live HTTP %s" % st)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
