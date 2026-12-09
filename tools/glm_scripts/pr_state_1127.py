#!/usr/bin/env python3
"""Состояние PR #2 форка: head, агрегаты GitHub, mergeable_state и сводка проверок.

Числа GitHub (commits/additions/deletions/changed_files) сверяются с локальным
агрегатом, который печатает тело PR, поэтому скрипт выводит и то, и другое рядом.
Токен берётся из credential helper и не печатается.
"""
import json
import os
import subprocess
import sys
import urllib.request

REPO_DIR = r"E:/eXample/Documents/Source/Github/Fork/github_desktop_bahooo"
API = "https://api.github.com/repos/bahooo22/github_desktop/pulls/2"
CHECKS = "https://api.github.com/repos/bahooo22/github_desktop/commits/%s/check-runs"


def read_token():
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    proc = subprocess.run(
        ["git", "credential", "fill"],
        cwd=REPO_DIR,
        input=b"protocol=https\nhost=github.com\n\n",
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=30,
    )
    if proc.returncode != 0:
        raise SystemExit("git credential fill вернул rc=%d" % proc.returncode)
    for line in proc.stdout.decode("utf-8", "replace").splitlines():
        if line.startswith("password="):
            return line[len("password=") :].strip()
    raise SystemExit("git credential fill не выдал поле password")


def get(url, token):
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": "Bearer " + token,
            "User-Agent": "bahooo-pr-state",
        },
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main():
    token = read_token()
    pr = get(API, token)
    head = pr["head"]["sha"][:10]
    print(
        "PR #%s state=%s draft=%s updated_at=%s"
        % (pr["number"], pr["state"], pr["draft"], pr["updated_at"])
    )
    print("head=%s base=%s" % (head, pr["base"]["sha"][:10]))
    print(
        "github: commits=%s files=%s add=%s del=%s"
        % (pr["commits"], pr["changed_files"], pr["additions"], pr["deletions"])
    )
    print("mergeable=%s mergeable_state=%s" % (pr["mergeable"], pr["mergeable_state"]))
    live = pr.get("body") or ""
    print("live body_len=%d" % len(live))
    # Якоря не переписывать второй раз: ту же мерку stale проверяет носитель тела PR,
    # здесь она вызывается по живому телу с GitHub, а не по файлу.
    scripts = os.path.join(
        r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts")
    sys.path.insert(0, scripts)
    import patch_pr_body_1126 as body_carrier

    with open(body_carrier.BODY_PATH, encoding="utf-8") as handle:
        file_body = handle.read()
    commits, files, adds, dels, problems = body_carrier.stale_checks(live)
    print("git live aggregate: %d/%d/+%d/-%d, проблем в живом теле: %d"
          % (commits, files, adds, dels, len(problems)))
    for problem in problems:
        print("  ПРОБЛЕМА:", problem)
    print("тело: файл=%d байт, live=%d байт, совпадают=%s"
          % (len(file_body.encode()), len(live.encode()),
             file_body.strip() == live.strip()))

    runs = get(CHECKS % head, token).get("check_runs", [])
    buckets = {}
    for run in runs:
        key = "%s/%s" % (run["status"], run.get("conclusion"))
        buckets[key] = buckets.get(key, 0) + 1
    print("checks on head: total=%d %s" % (len(runs), json.dumps(buckets, sort_keys=True)))
    for run in runs:
        if run["status"] != "completed":
            print("  in_progress: %s" % run["name"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
