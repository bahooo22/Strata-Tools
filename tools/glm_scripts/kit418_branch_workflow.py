"""Сверка workflow между ветвями: есть ли дешёвый гейт релиза в той ветке, что зовём пробой.

    python kit418_branch_workflow.py                      # main против kit-ci-live
    python kit418_branch_workflow.py --file X.yml         # другой workflow
    python kit418_branch_workflow.py --needle 'Текст шага'

Смысл: проба отказа по несуществующему релизу запускается на конкретном ref, и утверждать
что-то об её исходе можно только если на этом ref тот же код гейта. Различающиеся байты
печатаются построчно, иначе прогон на устаревшей ветке выглядел бы проверкой основной.
Токен берётся из git credential fill и никогда не печатается.
"""
from __future__ import annotations

import difflib
import subprocess
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
REPO = "bahooo22/Strata"
FILE = ".github/workflows/kit-release.yml"
REFS = ("main", "kit-ci-live")
# Шаг, который обязан предшествовать тулчейну: без него проба не отличает «релиза нет»
# от «сборка упала», и оба исхода читаются одинаково.
GATES = ("Есть ли релиз", "Гейт переносимости текстовых входов")


def token() -> str:
    out = subprocess.run(["git", "credential", "fill"],
                         input="protocol=https\nhost=github.com\n\n",
                         capture_output=True, text=True, check=True).stdout
    for line in out.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    raise SystemExit("нет пароля в git credential fill")


TOK = token()


def get(url: str):
    req = urllib.request.Request(url, headers={
        "Authorization": "Bearer " + TOK,
        "Accept": "application/vnd.github.raw+json",
        "User-Agent": "kit418-branch-workflow",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")[:400]


def main() -> int:
    a = sys.argv
    path = FILE
    if "--file" in a:
        path = a[a.index("--file") + 1]
    needles = list(GATES)
    if "--needle" in a:
        needles = [a[a.index("--needle") + 1]]
    texts = {}
    for ref in REFS:
        st, body = get("%s/repos/%s/contents/%s?ref=%s" % (API, REPO, path, ref))
        if st != 200:
            print("ref %s: файл не отдан (st=%s) - сверка не состоялась" % (ref, st))
            return 2
        texts[ref] = body
    for ref in REFS:
        found = [n for n in needles if n in texts[ref]]
        print("ref %-12s строк %5d  гейты: %s" % (
            ref, len(texts[ref].splitlines()), ", ".join(found) if found else "НЕТ НИ ОДНОГО"))
    diff = list(difflib.unified_diff(texts[REFS[0]].splitlines(), texts[REFS[1]].splitlines(),
                                     REFS[0], REFS[1], n=0, lineterm=""))
    if not diff:
        print("файлы идентичны байт-в-байт - проба на любом из двух ref меряет один код")
    else:
        print("различий %d строк:" % len(diff))
        for line in diff[:60]:
            print("  " + line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
