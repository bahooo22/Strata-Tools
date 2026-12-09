"""Детальная съёмка CI-запусков PR: runs, джобы, контроль master и вердикт «кто виноват».

    python ci_pr_runs_detail.py [--selftest] [--pr repo:number ...] [--no-control]

Без аргументов съёмает четыре PR из DEFAULT. Печатает:
  1) head SHA и список всех workflow-запусков PR (id, имя, событие, status/conclusion);
  2) для каждого запуска с не-успешным итогом — джобы (имя, status, conclusion);
  3) контроль: последние 5 запусков того же workflow на master (доля fail) и вердикт.

Вердикт classify() — чистая функция без сети, её проверяет --selftest.
Токен берётся из git credential fill и не печатается.
"""
from __future__ import annotations

import json
import subprocess
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
DEFAULT = [("Niko1221/Strata", 5466), ("Niko1221/Strata", 5467),
           ("Niko1221/Strata", 5468), ("ggml-org/llama.cpp", 31850)]
OK_CONCLUSION = ("success", "skipped", "neutral")

TOK = ""


def token() -> str:
    out = subprocess.run(["git", "credential", "fill"],
                         input="protocol=https\nhost=github.com\n\n",
                         capture_output=True, text=True, check=True).stdout
    for line in out.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    raise SystemExit("нет пароля в credential helper")


def get(path: str):
    req = urllib.request.Request(API + path, headers={
        "Authorization": "token " + TOK, "Accept": "application/vnd.github+json",
        "User-Agent": "strata-ci-checklist/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def runs_of(repo: str, sha: str) -> list:
    out, page = [], 1
    while True:
        d = get("/repos/%s/actions/runs?head_sha=%s&per_page=100&page=%d" % (repo, sha, page))
        out.extend(d["workflow_runs"])
        if len(out) >= d["total_count"] or not d["workflow_runs"]:
            return out
        page += 1


def jobs_of(repo: str, run_id: int) -> list:
    try:
        return get("/repos/%s/actions/runs/%d/jobs?per_page=100" % (repo, run_id))["jobs"]
    except Exception as e:
        return [{"name": "<jobs: %s>" % e, "status": "unknown", "conclusion": None}]


def master_workflows(repo: str) -> dict:
    """имя workflow -> числовой id файла (для контроля по master)."""
    m = {}
    page = 1
    while True:
        d = get("/repos/%s/actions/workflows?per_page=100&page=%d" % (repo, page))
        for w in d["workflows"]:
            m[w["name"]] = w["id"]
        if len(m) >= d["total_count"] or not d["workflows"]:
            return m
        page += 1


def master_fails(repo: str, wf_id: int, n: int = 5, branch: str = "master") -> tuple:
    """(число не-успешных среди последних n push-запусков базовой ветки, всего просмотрено)."""
    try:
        d = get("/repos/%s/actions/workflows/%d/runs?branch=%s&event=push&per_page=%d"
                % (repo, wf_id, branch, n))
    except Exception:
        return (-1, 0)
    rs = d["workflow_runs"]
    bad = sum(1 for r in rs if r.get("conclusion") not in OK_CONCLUSION + (None,))
    return (bad, len(rs))


def classify(run: dict, jobs: list, ctrl: tuple) -> str:
    """Вердикт по запуску. ctrl = (fail_на_master, просмотрено_на_master) или None."""
    status, concl = run.get("status"), run.get("conclusion")
    if status == "action_required" or concl == "action_required":
        return "ЖДЁТ ОДОБРЕНИЯ мейнтейнера (PR из форка) - кода не компилировался"
    if concl == "cancelled":
        return "ОТМЕНЁН (concurrency/новый push) - не сигнал"
    if concl in OK_CONCLUSION:
        return "зелёный"
    failing = [j["name"] for j in jobs
               if j.get("conclusion") not in OK_CONCLUSION + (None,) or j.get("status") == "failure"]
    if not failing:
        return "НЕ РАЗОБРАНО: запуск красный, а джоб нет (валидация workflow / 404 джоб)"
    bad, seen = ctrl if ctrl else (-1, 0)
    if bad < 0:
        return "НАША ПРАВКА? контроль master недоступен: " + ", ".join(failing)
    if seen and bad == seen:
        return "НЕ НАШ КОД: тот же workflow красен на всех %d последних push master" % seen
    if bad:
        return "СПОРНЫЙ: %d/%d push master красные, джобы: %s" % (bad, seen, ", ".join(failing))
    return "НАША ПРАВКА: master зелёный, у нас красные джобы: " + ", ".join(failing)


def one_pr(repo: str, num: int, control: bool) -> None:
    print("=" * 70)
    pr = get("/repos/%s/pulls/%d" % (repo, num))
    sha = pr["head"]["sha"]
    print("%s #%d  draft=%s mergeable=%s (%s)  head=%s" % (
        repo, num, pr.get("draft"), pr.get("mergeable"), pr.get("mergeable_state"), sha))
    print("   base=%s  changed=%s файлов, +%s/-%s" % (
        pr["base"]["ref"], pr.get("changed_files"), pr.get("additions"), pr.get("deletions")))
    runs = runs_of(repo, sha)
    print("workflow-запусков на head: %d" % len(runs))
    wfids = master_workflows(repo) if control else {}
    ctrl_cache: dict = {}
    for r in sorted(runs, key=lambda x: (x.get("conclusion") in OK_CONCLUSION, x["name"])):
        jobs = []
        if r.get("conclusion") not in OK_CONCLUSION or r.get("status") == "action_required":
            jobs = jobs_of(repo, r["id"])
        ctrl = None
        if control and r["name"] in wfids:
            if wfids[r["name"]] not in ctrl_cache:
                ctrl_cache[wfids[r["name"]]] = master_fails(repo, wfids[r["name"]])
            ctrl = ctrl_cache[wfids[r["name"]]]
        print("  [%s/%s] %-38s id=%s  %s" % (
            r["status"], r.get("conclusion"), r["name"], r["id"], classify(r, jobs, ctrl)))
        for j in jobs:
            if j.get("conclusion") not in OK_CONCLUSION or j.get("status") not in ("completed",):
                print("        джоба: %-40s [%s/%s]" % (
                    j["name"], j.get("status"), j.get("conclusion")))
        print("        лог:  https://github.com/%s/actions/runs/%d  (zip: /api.github.com/repos/%s/actions/runs/%d/logs)"
              % (repo, r["id"], repo, r["id"]))


def selftest() -> int:
    """4 контролируемых кейса на классификаторе + самотест разбора полей."""
    fails = 0
    cases = [
        ({"status": "completed", "conclusion": "action_required"}, [], (0, 5),
         "ЖДЁТ ОДОБРЕНИЯ", "action_required не должен читаться как провал сборки"),
        ({"status": "completed", "conclusion": "failure"},
         [{"name": "windows", "status": "completed", "conclusion": "failure"}], (5, 5),
         "НЕ НАШ КОД", "красный и у нас, и на всём master"),
        ({"status": "completed", "conclusion": "failure"},
         [{"name": "cuda", "status": "completed", "conclusion": "failure"}], (0, 5),
         "НАША ПРАВКА", "master зелёный -> виноват диф"),
        ({"status": "completed", "conclusion": "cancelled"},
         [{"name": "cpu", "status": "completed", "conclusion": "cancelled"}], (0, 5),
         "ОТМЕНЁН", "concurrency-отмена не сигнал"),
    ]
    for run, jobs, ctrl, want, why in cases:
        got = classify(run, jobs, ctrl)
        ok = got.startswith(want)
        print("  %-8s %s%s" % ("OK" if ok else "FAIL", why, "" if ok else " -> '%s'" % got))
        if not ok:
            fails += 1
    # самотест: зелёный запуск не должен давать ни одной красной джобы в разборе
    if classify({"status": "completed", "conclusion": "success"}, [], (3, 5)) != "зелёный":
        print("  FAIL    зелёный запуск классифицирован не как 'зелёный'")
        fails += 1
    else:
        print("  OK      зелёный запуск -> 'зелёный', контроль master не нужен")
    print("selftest: %d отказов" % fails)
    return 1 if fails else 0


def why_no_push(repo: str, wfid: int, branch: str) -> str:
    """Чем объясняется 0 push-запусков: нет запусков вообще, только PR-события, или другая ветка."""
    d = get("/repos/%s/actions/workflows/%d/runs?per_page=20" % (repo, wfid))
    rs = d["workflow_runs"]
    if not rs:
        return "НЕТ ДАННЫХ: у workflow вообще не было запусков"
    events = sorted({r.get("event") for r in rs})
    branches = sorted({(r.get("head_branch") or "?") for r in rs})
    return ("НЕТ ДАННЫХ: последние %d запусков только на событиях %s (push в %s не было, "
            "ветки: %s)" % (len(rs), ",".join(events), branch, ",".join(branches)))


def master_only(repo: str, names: list, n: int, branch: str = "master") -> int:
    """Контрольная линия: последние n push-запусков базовой ветки по каждому workflow."""
    wfids = master_workflows(repo)
    print("репозиторий %s, контроль по %d последних push %s" % (repo, n, branch))
    for name in names:
        if name not in wfids:
            print("  %-34s НЕТ ТАКОГО WORKFLOW" % name)
            continue
        bad, seen = master_fails(repo, wfids[name], n, branch)
        line = "  %-34s %s/%s красных" % (name, bad, seen)
        if not seen:
            line += "  -> " + why_no_push(repo, wfids[name], branch)
        elif bad == seen:
            line += "  -> ВСЕГДА КРАСНЫЙ (не наш код)"
        elif bad == 0:
            line += "  -> зелёный на %s (красный у нас = наш диф)" % branch
        else:
            line += "  -> плавающий (%d из %d)" % (bad, seen)
        print(line)
    return 0


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Не ходить по редиректу: эндпоинт логов отдаёт 302 на подписанный zip, качать его не нужно."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def artifacts_mode(repo: str, ids: list, branch: str = "master") -> int:
    print("репозиторий %s: артефакты и живость эндпоинта логов (контроль по %s)" % (repo, branch))
    if "last3" in ids:      # контроль: три последних успешных push-запуска базовой ветки
        d = get("/repos/%s/actions/runs?branch=%s&event=push&per_page=20" % (repo, branch))
        ids = [str(r["id"]) for r in d["workflow_runs"]
               if r.get("conclusion") == "success"][:3] + [x for x in ids if x != "last3"]
    for rid in ids:
        rid = int(rid)
        try:
            a = get("/repos/%s/actions/runs/%d/artifacts?per_page=100" % (repo, rid))
            # run-level эндпоинт отдаёт поле "artifacts", репозиторий-level - "workflow_artifacts"
            items = a.get("artifacts", a.get("workflow_artifacts"))
            if items is None:
                cnt = "артефакты: нет ожидаемого поля, ключи ответа %s" % sorted(a)
            else:
                cnt = "артефактов %d%s" % (a["total_count"],
                                          (": " + ", ".join(x["name"] for x in items[:6])) if items else "")
        except urllib.error.HTTPError as e:
            cnt = "артефакты: HTTP %s" % e.code
        op = urllib.request.build_opener(_NoRedirect)
        req = urllib.request.Request(
            "%s/repos/%s/actions/runs/%d/logs" % (API, repo, rid),
            headers={"Authorization": "token " + TOK, "Accept": "application/vnd.github+json",
                     "User-Agent": "strata-ci-checklist/1.0"})
        try:
            with op.open(req, timeout=60) as r:
                logs = "код %s (отдал тело без редиректа)" % r.status
        except urllib.error.HTTPError as e:
            loc = e.headers.get("Location")
            if e.code in (301, 302, 303, 307) and loc:
                logs = "код %s -> подписанный zip (%d байт в URL)" % (e.code, len(loc))
            else:
                logs = "код %s %s" % (e.code, e.reason)
        print("  run %-12d %s | логи: %s" % (rid, cnt, logs))
    return 0


def main() -> int:
    if "--selftest" in sys.argv:
        return selftest()
    global TOK
    TOK = token()
    args = sys.argv[1:]
    if "--artifacts" in args:
        i = args.index("--artifacts")
        rest = args[i + 1:]
        branch = "master"
        if "--branch" in rest:
            j = rest.index("--branch")
            branch = rest[j + 1]
            rest = rest[:j] + rest[j + 2:]
        return artifacts_mode(rest[0], rest[1:], branch)
    if "--master-only" in args:
        i = args.index("--master-only")
        rest = args[i + 1:]
        branch = "master"
        if "--branch" in rest:
            j = rest.index("--branch")
            branch = rest[j + 1]
            rest = rest[:j] + rest[j + 2:]
        repo = rest[0]
        n = int(rest[1]) if len(rest) > 1 and rest[1].isdigit() else 5
        names = rest[2:] or [
            "EditorConfig Checker", "Code Style Checker", "Behavior Check", "CI (cpu)",
            "CI (CUDA, ubuntu)", "Server", "Models Backend Check", "HIP quality check",
            "CI (wasm)", "CI (self-hosted CUDA backend)"]
        return master_only(repo, names, n, branch)
    control = "--no-control" not in sys.argv
    pairs = DEFAULT
    args = sys.argv[1:]
    if "--pr" in args:
        i = args.index("--pr")
        pairs = []
        for item in args[i + 1:]:
            repo, _, num = item.partition(":")
            pairs.append((repo, int(num)))
    for repo, num in pairs:
        one_pr(repo, num, control)
    return 0


if __name__ == "__main__":
    sys.exit(main())
