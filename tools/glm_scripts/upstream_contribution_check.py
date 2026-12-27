"""Наши обращения в апстрим: PR и issue в desktop/desktop плюс все PR нашего форка.

Носитель, а не tool-вызов MCP: API-токен берётся `git credential fill` внутри процесса и не
печатается. Печатает только номер, состояние, заголовок и даты — их достаточно, чтобы ответить на
вопрос «опубликовано ли предложение апстриму».

Использование:
  python -X utf8 upstream_contribution_check.py
"""

import json
import os
import subprocess
import urllib.error
import urllib.request

REPO_DIR = r"E:/eXample/Documents/Source/Github/Fork/github_desktop_bahooo"
FORK = "bahooo22/github_desktop"
UPSTREAM = "desktop/desktop"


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
        with urllib.request.urlopen(req, timeout=90) as resp:
            return resp.status, json.load(resp)
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode() or "{}")


def show(items, label):
    print(f"{label}: всего {len(items)}")
    for it in items:
        kind = "PR" if "pull_request" in it else "issue"
        merged = ""
        if kind == "PR":
            merged = " merged" if it.get("merged_at") else f" state={it.get('state')}"
        else:
            merged = f" state={it.get('state')}"
        print(
            f"  {kind} #{it['number']}{merged}  "
            f"{(it.get('title') or '')[:78]}  "
            f"создан {it.get('created_at', '')[:10]} изменён {it.get('updated_at', '')[:10]}"
        )


def main():
    tok = token()
    http, me = api("GET", "https://api.github.com/user", tok)
    print(f"аккаунт http={http} login={me.get('login')} id={me.get('id')}")

    # 1. Всё, что мы создали в апстриме (search отдаёт и PR, и issue одним списком).
    http, res = api(
        "GET",
        f"https://api.github.com/search/issues?q=repo:{UPSTREAM}+author:bahooo22"
        "&per_page=50&sort=created&order=desc",
        tok,
    )
    print(f"\nsearch repo:{UPSTREAM} author:bahooo22 http={http} total_count={res.get('total_count')}")
    show(res.get("items", []), "в апстриме от нас")

    # 2. Наш форк: состояние всех PR (там живёт серия локализации).
    http, prs = api(
        "GET",
        f"https://api.github.com/repos/{FORK}/pulls?state=all&per_page=30&sort=created&direction=desc",
        tok,
    )
    print(f"\nrepos/{FORK}/pulls?state=all http={http}")
    show(prs if isinstance(prs, list) else [prs], "PR форка")

    # 3. Ветка-источник предложения, если она ещё живёт в апстриме как форк-копия.
    http, forks = api(
        "GET", f"https://api.github.com/repos/{UPSTREAM}/forks?per_page=100", tok
    )
    mine = [f["full_name"] for f in forks if isinstance(forks, list) and f["owner"]["login"] == "bahooo22"]
    print(f"\nforks апстрима с нашим именем: {mine if mine else 'нет в первых 100'} http={http}")


if __name__ == "__main__":
    main()
