"""Мержит PR форка и печатает доказательство: состояние, head, мерж-коммит.

Отдельный носитель, а не tool-вызов MCP: GitHub MCP в этом дереве не работает ни на запись, ни на
чтение, а токен берётся `git credential fill` внутри процесса и не печатается. Мерж — необратимое
действие на общей площади, поэтому по умолчанию только `--check`; `--merge` отправляет PUT.

Использование:
  python -X utf8 merge_pr_1127.py --pr 4           # проверка: state / mergeable_state / сводка проверок
  python -X utf8 merge_pr_1127.py --pr 4 --merge    # PUT /merge (merge commit, head sha фиксируется)
"""

import argparse
import json
import os
import subprocess
import time
import urllib.error
import urllib.request

REPO_DIR = r"E:/eXample/Documents/Source/Github/Fork/github_desktop_bahooo"
OWNER_REPO = "bahooo22/github_desktop"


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


def report(pr):
    print(
        f"state={pr.get('state')} merged={pr.get('merged')} "
        f"mergeable={pr.get('mergeable')} mergeable_state={pr.get('mergeable_state')} "
        f"head={pr.get('head', {}).get('sha', '')[:10]} base={pr.get('base', {}).get('sha', '')[:10]} "
        f"commits={pr.get('commits')} files={pr.get('changed_files')} "
        f"+{pr.get('additions')}/-{pr.get('deletions')}"
    )


def checks(tok, sha):
    """Сводка check-runs — по той же площадке, что и аннотации: без токена она отдаёт 200."""
    url = (
        f"https://api.github.com/repos/{OWNER_REPO}"
        f"/commits/{sha}/check-runs?per_page=100"
    )
    http, data = api("GET", url, tok)
    runs = data.get("check_runs", [])
    tally = {}
    for run in runs:
        key = f"{run['status']}:{run['conclusion']}"
        tally[key] = tally.get(key, 0) + 1
    print(f"check-runs http={http} всего={len(runs)}")
    for key in sorted(tally):
        print(f"  {key} x{tally[key]}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--pr', type=int, required=True)
    ap.add_argument('--merge', action='store_true', help='отправить PUT /merge, иначе только проверка')
    args = ap.parse_args()
    api_url = f"https://api.github.com/repos/{OWNER_REPO}/pulls/{args.pr}"

    tok = token()
    http, pr = api("GET", api_url, tok)
    print(f"GET http={http}")
    report(pr)
    head = pr.get("head", {}).get("sha", "")
    checks(tok, head)

    if not args.merge:
        print("DRY: PUT /merge не отправлялся")
        return

    if pr.get("state") != "open":
        raise SystemExit(f"PR не открыт (state={pr.get('state')}) — мерж не нужен")
    if pr.get("mergeable_state") != "clean":
        raise SystemExit(f"mergeable_state={pr.get('mergeable_state')} — не мержим")

    # Эндпоинт мержа — PUT (POST отдаёт 404 на том же пути, замер 27.11).
    http, res = api("PUT", f"{api_url}/merge", tok, {"sha": head, "merge_method": "merge"})
    print(f"PUT /merge http={http} merged={res.get('merged')} sha={res.get('sha', '')[:10]} msg={res.get('message', '')!r}")
    if http != 200:
        raise SystemExit("мерж не состоялся")

    for _ in range(10):
        _, after = api("GET", api_url, tok)
        if after.get("merged"):
            print(
                f"echo: merged=True merge_commit_sha={after.get('merge_commit_sha', '')[:10]} "
                f"state={after.get('state')}"
            )
            return
        time.sleep(3)
    print("echo: merged всё ещё False после 30 с — перечитать вручную")


if __name__ == "__main__":
    main()
