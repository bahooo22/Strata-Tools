"""Ждёт завершения прогонов комплекта и печатает вердикты (без токена в выводе).

    python kit418_wait.py                 # ждёт все три, дедлайн 3 ч
    python kit418_wait.py --once          # один снимок статуса и выход

Для упавших печатает job'ы и шаги с ошибкой.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
import urllib.error
import urllib.request

API = "https://api.github.com"
DEADLINE_S = 3 * 3600
POLL_S = 120
WANTED = (
    ("bahooo22/Strata", "Kit release (portable gpu-infer-kit)"),
    ("bahooo22/Strata", "Kit build (Strata CUDA servers)"),
    ("bahooo22/llama.cpp", "Kit build (llama.cpp CUDA servers)"),
)


def token() -> str:
    out = subprocess.run(["git", "credential", "fill"],
                         input="protocol=https\nhost=github.com\n\n",
                         capture_output=True, text=True, check=True).stdout
    for line in out.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    raise SystemExit("нет пароля в git credential fill")


TOK = token()


def get(path: str, accept="application/vnd.github+json"):
    r = urllib.request.Request(API + path, headers={
        "Authorization": "token " + TOK, "Accept": accept,
        "User-Agent": "strata-kit-ci/1.0", "X-GitHub-Api-Version": "2022-11-28"})
    try:
        with urllib.request.urlopen(r, timeout=90) as resp:
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, {"error": e.read().decode("utf-8", "replace")[:300]}


def latest_runs():
    found = {}
    for repo, name in WANTED:
        st, body = get("/repos/%s/actions/runs?per_page=20" % repo)
        if st != 200:
            print("список runs не удался: %s st=%s %s" % (repo, st, body))
            continue
        for r in body.get("workflow_runs", []):
            if r["name"] == name:
                prev = found.get((repo, name))
                if prev is None or r["id"] > prev["id"]:
                    found[(repo, name)] = r
                break
    return found


def failure_detail(run_id: int) -> None:
    st, jobs = get("/repos/bahooo22/Strata/actions/runs/%d/jobs" % run_id)
    if st != 200:
        st2, jobs = get("/repos/bahooo22/llama.cpp/actions/runs/%d/jobs" % run_id)
    if st != 200 and st2 != 200:
        print("    jobs не удался")
        return
    for j in jobs.get("jobs", []):
        if j.get("conclusion") in (None, "success"):
            continue
        print("    job %s -> %s" % (j["name"], j.get("conclusion")))
        for s in j.get("steps", []):
            if s.get("conclusion") not in (None, "success", "skipped"):
                print("      step %-40s %s" % (s["name"][:40], s.get("conclusion")))


def progress_detail(repo: str, run_id: int) -> None:
    """Текущий шаг незавершённого прогона: 78 минут без строки шага - это гадание, а не наблюдение."""
    st, jobs = get("/repos/%s/actions/runs/%d/jobs" % (repo, run_id))
    if st != 200:
        print("    jobs не удался st=%s" % st)
        return
    for j in jobs.get("jobs", []):
        if j.get("status") == "completed":
            continue
        print("    job %s -> %s" % (j["name"][:60], j.get("status")))
        for s in j.get("steps", []):
            if s.get("status") in ("in_progress", "queued"):
                print("      шаг %-48s %s" % (str(s.get("name"))[:48], s.get("status")))


def snapshot(runs) -> bool:
    all_done = True
    for (repo, name), r in sorted(runs.items()):
        line = "%-18s %-34s run %-12s %-12s %-14s %-10s %s" % (
            repo.split("/")[1], name[:34], r["id"], r["event"], r["head_branch"],
            r["status"], r.get("conclusion"))
        print(line)
        if r["status"] != "completed":
            all_done = False
    return all_done


REPOS = ("bahooo22/Strata", "bahooo22/llama.cpp")


def runs_by_ids(ids):
    """Прогоны по точным id: последний на воркфлоу не покрывает репетицию на ветке-сцене.

    /actions/runs/{id} отдаёт репозиторий прогона, поэтому id перебирается по обоим форкам
    и берётся первый 200 - сверка по имени репозитория, а не по угаданному.
    """
    found = []
    for rid in ids:
        hit = None
        for repo in REPOS:
            st, body = get("/repos/%s/actions/runs/%s" % (repo, rid))
            if st == 200:
                hit = (repo, body)
                break
        if hit is None:
            print("прогон %s не найден ни в одном форке - проверка не состоялась" % rid)
            return None
        found.append(hit)
    return found


def snapshot_ids(entries) -> bool:
    all_done = True
    for repo, r in entries:
        line = "%-12s run %-12s %-18s %-12s %-14s %-10s %s" % (
            repo.split("/")[1], r["id"], r["name"][:18], r["event"], r["head_branch"],
            r["status"], r.get("conclusion"))
        print(line)
        if r["status"] != "completed":
            all_done = False
            progress_detail(repo, r["id"])
    return all_done


def main() -> int:
    once = "--once" in sys.argv
    ids = [a for a in sys.argv[1:] if a.isdigit()]
    started = time.time()
    while True:
        if ids:
            entries = runs_by_ids(ids)
            if entries is None:
                return 2
            print("--- снимок %s (по id) ---" % time.strftime("%H:%M:%S", time.gmtime()))
            done = snapshot_ids(entries)
            if once or done:
                for repo, r in entries:
                    if r.get("conclusion") not in (None, "success"):
                        print("  детали отказа %s/%s:" % (repo, r["name"]))
                        failure_detail(r["id"])
                print("ВСЕ ЗАВЕРШЕНЫ" if done else "однократный снимок")
                return 0
        else:
            runs = latest_runs()
            if not runs:
                print("ни одного нужного прогона не найдено - проверка не состоялась")
                return 2
            print("--- снимок %s ---" % time.strftime("%H:%M:%S", time.gmtime()))
            done = snapshot(runs)
            if once or done:
                for (repo, name), r in sorted(runs.items()):
                    if r.get("conclusion") not in (None, "success"):
                        print("  детали отказа %s/%s:" % (repo, name))
                        failure_detail(r["id"])
                print("ВСЕ ЗАВЕРШЕНЫ" if done else "однократный снимок")
                return 0
        if time.time() - started > DEADLINE_S:
            print("дедлайн 3 ч истёк - прогоны не завершены, это не вердикт")
            return 2
        time.sleep(POLL_S)


if __name__ == "__main__":
    sys.exit(main())
