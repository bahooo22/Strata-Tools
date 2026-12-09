#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""kit484: приёмка пуша f89f40d5 живыми копиями.

Две меры, обе по первичнику:
1) сырой текст README-пары из raw.githubusercontent на main - в нём обязана читаться
   новая формулировка и отсутствовать прежняя;
2) список прогонов каждого workflow форка - ни один прогон не обязан был начаться
   после времени пуша, потому что компиляция запускается только по требованию.

Коды: 0 - принято, 1 - находки, 2 - проверка не состоялась.
"""
import json
import re
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone

REPO = "bahooo22/Strata"
GIT_REPO = r"C:\Projects\Strata-3060Ti\engine"
UA = {"User-Agent": "kit484-push-acceptance"}
# Проверяемый ref принимается аргументом: приёмка нужна после каждого пуша, а запись
# конкретного хеша в константу превращала бы меру в одноразовую.
REF = sys.argv[1] if len(sys.argv) > 1 else "origin/main"

CHECKS = [
    ("packaging/kit/README.ru.md",
     "не про байты, а про способ мерить",
     "Граница стала уже"),
    ("packaging/kit/README.en.md",
     "about the way the check was done",
     "The boundary became narrower"),
]


def die(msg):
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %s" % msg)
    raise SystemExit(2)


def bad(msg):
    print("НАХОДКА: %s" % msg)
    return 1


def http(url, raw=False):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90) as r:
            data = r.read()
            return r.status, data if raw else json.loads(data.decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, e.read()[:200].decode("utf-8", "replace")
    except Exception as e:
        die("сбой запроса %s: %s" % (url.split("?")[0], e))


def git(*args):
    p = subprocess.run(["git", "-C", GIT_REPO] + list(args),
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        die("git %s отказал: %s" % (" ".join(args), p.stderr.strip()[:200]))
    return p.stdout.strip()


def main():
    findings = 0
    # Время пуша берём из коммит-объекта: локальные часы и отметка Actions расходятся,
    # а сравнивать надо с тем, что записал git.
    push_utc = git("log", "-1", "--format=%cI", REF)
    push_dt = datetime.fromisoformat(push_utc).astimezone(timezone.utc)
    tip = git("rev-parse", "origin/main")
    print("приёмка пуша: ref=%s origin/main=%s время пуша=%s" % (REF[:8], tip[:8], push_utc))
    if not tip.startswith(REF):
        findings += bad("origin/main=%s не равен принятому %s" % (tip[:8], REF[:8]))

    for path, needle, obsolete in CHECKS:
        url = "https://raw.githubusercontent.com/%s/%s/%s" % (REPO, tip, path)
        st, body = http(url, raw=True)
        if st != 200 or not isinstance(body, bytes):
            die("raw %s отдал HTTP %s - живую копию не прочитать" % (path, st))
        text = body.decode("utf-8", "replace")
        hit = needle in text
        old = obsolete in text
        print("  %s: байт=%d новая формулировка=%s прежняя=%s"
              % (path, len(body), "есть" if hit else "НЕТ", "есть" if old else "нет"))
        if not hit:
            findings += bad("в живой копии %s нет новой формулировки (%r) - пуш не дошёл до raw"
                            % (path, needle))
        if old:
            findings += bad("в живой копии %s читается прежняя формулировка (%r)" % (path, obsolete))

    # Состав workflow-файлов берём из дерева, а не из памяти: лишняя запись в списке
    # означала бы, что меряем файл, которого в форке нет.
    files = [f for f in git("ls-tree", "--name-only", "%s:.github/workflows" % tip).splitlines() if f]
    print("  workflow-файлов в дереве: %d - %s" % (len(files), ", ".join(files)))
    for wf in files:
        st, runs = http("https://api.github.com/repos/%s/actions/workflows/%s/runs?per_page=5" % (REPO, wf))
        if st != 200 or not isinstance(runs, dict):
            die("список прогонов %s: HTTP %s" % (wf, st))
        rs = runs.get("workflow_runs") or []
        fresh = [r for r in rs
                 if datetime.fromisoformat(str(r["created_at"]).replace("Z", "+00:00")) > push_dt]
        line = "; ".join("run_id=%s event=%s conclusion=%s created=%s"
                         % (r.get("id"), r.get("event"), r.get("conclusion"), r.get("created_at"))
                         for r in rs[:2]) or " прогонов нет"
        print("  %s: всего в списке=%d после пуша=%d | %s" % (wf, len(rs), len(fresh), line))
        if fresh:
            findings += bad("%s: после пуша начат %d прогон(ов) - компиляция должна идти только по требованию"
                            % (wf, len(fresh)))

    print("ИТОГ: находок=%d" % findings)
    if findings:
        raise SystemExit(1)
    print("ВЕРДИКТ: пуш принят живой копиями, новых прогонов после пуша нет")


if __name__ == "__main__":
    main()
