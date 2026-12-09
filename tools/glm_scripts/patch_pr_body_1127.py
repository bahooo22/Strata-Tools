"""Патчит тело PR #3 файлом с диска и сверяет его числа с живым деревом.

Зачем отдельный носитель, а не правка через MCP: тело лежит в `glm/…_session/` и весит десятки
килобайт — перепечатывать его в аргумент tool-вызова значит открыть новую площадь утечек (урок
23.11). Сюда же — проверка, что агрегат серии в теле не устарел: после каждой пересъёмки мер ветка
переписывается, и «12 коммитов» в теле могло разъехаться с `git diff --numstat`.

Использование:
  python -X utf8 patch_pr_body_1127.py            # только сверка (dry)
  python -X utf8 patch_pr_body_1127.py --send     # PATCH /pulls/3
"""

import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request

REPO_DIR = r"E:/eXample/Documents/Source/Github/Fork/github_desktop_bahooo"
BODY = (
    r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/"
    r"2026-11-27_session/pr-body-upstream-sync-1127.md"
)
API = "https://api.github.com/repos/bahooo22/github_desktop/pulls/3"
LEAKCHECK = r"E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"


def token():
    proc = subprocess.run(
        ["git", "credential", "fill"],
        cwd=REPO_DIR,
        input="protocol=https\nhost=github.com\n\n",
        capture_output=True,
        text=True,
        timeout=30,
        env=dict(os.environ, GIT_TERMINAL_PROMPT="0"),
    )
    for line in proc.stdout.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    raise SystemExit("credential helper не выдал токен")


def api(method, url, tok, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={
            "Authorization": "token " + tok,
            "User-Agent": "bahooo",
            "Accept": "application/vnd.github+json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, json.load(resp)
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode() or "{}")


def live_aggregate():
    mb = subprocess.run(
        ["git", "merge-base", "development", "HEAD"],
        cwd=REPO_DIR,
        capture_output=True,
        text=True,
    ).stdout.strip()
    commits = int(
        subprocess.run(
            ["git", "rev-list", "--count", f"{mb}..HEAD"],
            cwd=REPO_DIR,
            capture_output=True,
            text=True,
        ).stdout.strip()
    )
    numstat = subprocess.run(
        ["git", "diff", "--numstat", f"{mb}..HEAD"],
        cwd=REPO_DIR,
        capture_output=True,
        text=True,
    ).stdout
    files = adds = dels = 0
    for line in numstat.splitlines():
        parts = line.split("\t")
        if len(parts) >= 3 and parts[0].isdigit() and parts[1].isdigit():
            files += 1
            adds += int(parts[0])
            dels += int(parts[1])
    return mb[:10], commits, files, adds, dels


def main():
    send = "--send" in sys.argv
    body = open(BODY, encoding="utf-8").read()
    mb, commits, files, adds, dels = live_aggregate()
    print(f"live: merge-base={mb} commits={commits} files={files} +{adds}/-{dels}")

    # Числа в теле: русская и английская формулировки агрегата. Падеж («20 файлов» против
    # «12 файла») терпим, цифры — нет: сверка обязана ловить расхождение чисел, а не окончание.
    ru = re.search(
        r"(\d+) коммит\w*, (\d+) файл\w*, `\+(\d+)/-(\d+)`",
        body,
    )
    en = re.search(r"(\d+) commits, (\d+) files, `\+(\d+)/-(\d+)`", body)
    stale = 0
    for label, m in (("RU", ru), ("EN", en)):
        if m is None:
            print(f"{label}: формулировка агрегата НЕ НАЙДЕНА — сверка не состоялась")
            stale += 1
            continue
        claimed = tuple(int(x) for x in m.groups())
        live = (commits, files, adds, dels)
        ok = claimed == live
        stale += 0 if ok else 1
        print(f"{label}: в теле {claimed}, живьём {live} -> {'совпадают' if ok else 'РАСХОЖДЕНИЕ'}")

    leak = subprocess.run(
        [sys.executable, "-X", "utf8", LEAKCHECK, "--prose", BODY],
        capture_output=True,
        text=True,
    )
    print(f"leakcheck rc={leak.returncode} строк тела={len(body.splitlines())} байт={len(body.encode())}")
    if leak.returncode != 0:
        print(leak.stdout[-800:])
        raise SystemExit("скан не зелёный — не отправляем")

    if stale:
        raise SystemExit(f"stale={stale} — сначала правим числа в теле")

    if not send:
        print("DRY: PATCH не отправлялся")
        return

    tok = token()
    http, pr = api("PATCH", API, tok, {"body": body})
    print(
        f"PATCH http={http} state={pr.get('state')} merged={pr.get('merged')} "
        f"mergeable_state={pr.get('mergeable_state')} head={pr.get('head', {}).get('sha', '')[:10]} "
        f"commits={pr.get('commits')} files={pr.get('changed_files')} "
        f"+{pr.get('additions')}/-{pr.get('deletions')} body_len={pr.get('body_len', len(pr.get('body') or ''))}"
    )
    # Живое echo: перечитать PR и сравнить тело с файлом.
    _, after = api("GET", API, tok)
    same = (after.get("body") or "") == body
    print(f"echo: body_совпадает={same} url={after.get('html_url')}")


if __name__ == "__main__":
    main()
