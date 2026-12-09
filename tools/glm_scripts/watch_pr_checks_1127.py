"""Ждёт окончания проверок PR и печатает сводку: сколько success / failure / skipped.

Носитель нужен, потому что GitHub MCP в этом дереве не работает ни на чтение, ни на запись, а
`git credential fill` даёт токен только внутри процесса. Опрос редкий (по умолчанию 60 с): проверки
Windows-сборки идут двадцать минут, и частый опрос только жжёт запросы.

Использование:
  python -X utf8 watch_pr_checks_1127.py --pr 4                # ждать до конца
  python -X utf8 watch_pr_checks_1127.py --pr 4 --once         # один снимок
"""

import argparse
import json
import os
import subprocess
import sys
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


def api(url, tok):
    req = urllib.request.Request(
        url,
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


def snapshot(tok, pr):
    _, data = api(f"https://api.github.com/repos/{OWNER_REPO}/pulls/{pr}", tok)
    head = data.get("head", {}).get("sha", "")
    _, runs = api(
        f"https://api.github.com/repos/{OWNER_REPO}/commits/{head}"
        "/check-runs?per_page=100",
        tok,
    )
    tally = {}
    pending = []
    failed = []
    for run in runs.get("check_runs", []):
        key = f"{run['status']}:{run['conclusion']}"
        tally[key] = tally.get(key, 0) + 1
        if run["status"] != "completed":
            pending.append(run["name"])
        elif run["conclusion"] in ("failure", "timed_out", "startup_failure"):
            failed.append((run["name"], run["id"], run["html_url"]))
    print(
        f"pr={pr} head={head[:10]} state={data.get('state')} "
        f"merged={data.get('merged')} mergeable_state={data.get('mergeable_state')} "
        f"всего={len(runs.get('check_runs', []))} "
        + " ".join(f"{k} x{v}" for k, v in sorted(tally.items())),
        flush=True,
    )
    if pending:
        print("  в работе: " + ", ".join(pending), flush=True)
    for name, run_id, url in failed:
        print(f"  ПАДЕНИЕ: {name} check-run id={run_id} {url}", flush=True)
    return data, tally, pending, len(runs.get("check_runs", [])), failed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pr", type=int, required=True)
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--interval", type=int, default=60)
    ap.add_argument("--limit", type=int, default=45, help="максимум итераций опроса")
    args = ap.parse_args()

    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    tok = token()
    for i in range(args.limit):
        data, tally, pending, total, failed = snapshot(tok, args.pr)
        if args.once:
            return
        # Пустой список — это не «всё зелёное»: GitHub ещё не зарегистрировал проверки.
        if total == 0:
            print(f"итерация {i + 1}: проверок ещё нет (всего=0) — ждём", flush=True)
            time.sleep(args.interval)
            continue
        if not pending:
            bad = [k for k in tally if k.endswith(":failure") or k.endswith(":timed_out")]
            print(f"DONE итерация={i + 1} всего={total} падений={len(bad)} {bad if bad else ''}")
            for name, run_id, _ in failed:
                print(f"  id={run_id} {name}")
            return
        time.sleep(args.interval)
    print("LIMIT: проверки не закончились в отведённое время")


if __name__ == "__main__":
    main()
