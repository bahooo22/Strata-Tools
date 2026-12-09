"""Печатает по одной строке на каждое ИЗМЕНЕНИЕ статуса прогонов комплекта.

Выходит 0, когда все три завершены; 2 - если за дедлайн статус не изменился ни у
одного (проверка не состоялась, а не «всё зелёное»).
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
import urllib.error
import urllib.request

API = "https://api.github.com"
WANTED = (
    ("bahooo22/Strata", "Kit release (portable gpu-infer-kit)"),
    ("bahooo22/Strata", "Kit build (Strata CUDA servers)"),
    ("bahooo22/llama.cpp", "Kit build (llama.cpp CUDA servers)"),
)
POLL_S = 150
DEADLINE_S = 4 * 3600


def token() -> str:
    out = subprocess.run(["git", "credential", "fill"],
                         input="protocol=https\nhost=github.com\n\n",
                         capture_output=True, text=True, check=True).stdout
    for line in out.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    raise SystemExit("нет пароля в git credential fill")


TOK = token()


def latest() -> dict:
    found = {}
    for repo, name in WANTED:
        try:
            r = urllib.request.Request(
                "%s/repos/%s/actions/runs?per_page=20" % (API, repo),
                headers={"Authorization": "token " + TOK,
                         "Accept": "application/vnd.github+json",
                         "User-Agent": "strata-kit-ci/1.0"})
            with urllib.request.urlopen(r, timeout=90) as resp:
                body = json.loads(resp.read() or b"{}")
        except (urllib.error.URLError, OSError) as e:
            print("NET список не удался %s: %s" % (repo, type(e).__name__))
            continue
        for run in body.get("workflow_runs", []):
            if run["name"] == name:
                found[(repo, name)] = run
                break
    return found


def run_status(repo: str, run: int) -> tuple:
    r = urllib.request.Request(
        "%s/repos/%s/actions/runs/%d" % (API, repo, run),
        headers={"Authorization": "token " + TOK,
                 "Accept": "application/vnd.github+json",
                 "User-Agent": "strata-kit-ci/1.0"})
    with urllib.request.urlopen(r, timeout=90) as resp:
        b = json.loads(resp.read() or b"{}")
    return (b["status"], b.get("conclusion"), b.get("display_title", ""))


def watch_one(repo: str, run: int, once: bool = False) -> int:
    """Ожидание КОНКРЕТНОГО прогона по id: список по имени берёт самый свежий,
    а тестовый dispatch перекрывает им настоящий релизный прогон.
    once=True - один снимок статуса без цикла ожидания."""
    started = time.time()
    seen = None
    while True:
        try:
            state = run_status(repo, run)
        except (urllib.error.URLError, OSError) as e:
            print("NET run %s: %s" % (run, type(e).__name__), flush=True)
            state = None
        if state and seen != state[:2]:
            seen = state[:2]
            print("%s | run %s | %s | %s" % (repo.split("/")[1], run,
                                             state[0], state[1]), flush=True)
        if seen and seen[0] == "completed":
            print("DONE run %s: %s" % (run, seen[1]), flush=True)
            return 0 if seen[1] == "success" else 1
        if once:
            print("run %s не завершён (вердикта нет)" % run, flush=True)
            return 2
        if time.time() - started > DEADLINE_S:
            print("ДЕДЛАЙН 4 ч - прогон %s не завершён, вердикта нет" % run, flush=True)
            return 2
        time.sleep(POLL_S)


def main() -> int:
    a = sys.argv
    if "--run" in a:
        repo = a[a.index("--repo") + 1] if "--repo" in a else "bahooo22/Strata"
        return watch_one(repo, int(a[a.index("--run") + 1]), once="--once" in a)
    seen: dict = {}
    started = time.time()
    while True:
        runs = latest()
        for (repo, name), r in sorted(runs.items()):
            key = (repo.split("/")[1], name)
            state = (r["status"], r.get("conclusion"))
            if seen.get(key) != state:
                seen[key] = state
                print("%s | %s | run %s | %s | %s" % (
                    repo.split("/")[1], name[:40], r["id"],
                    r["head_branch"], " ".join(str(x) for x in state)), flush=True)
        if runs and all(v["status"] == "completed" for v in runs.values()) \
                and len(seen) == len(WANTED):
            bad = [k for k, v in seen.items() if v[1] != "success"]
            print("ALL DONE: %d прогонов, не-успех: %s" % (
                len(seen), ", ".join("%s/%s" % k for k in bad) if bad else "нет"), flush=True)
            return 0
        if time.time() - started > DEADLINE_S:
            print("ДЕДЛАЙН 4 ч - прогоны не завершены, вердикта нет", flush=True)
            return 2
        time.sleep(POLL_S)


if __name__ == "__main__":
    sys.exit(main())
