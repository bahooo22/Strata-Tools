#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
import pathlib
import re
import subprocess
import sys

REPO = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine")
PYTHON = REPO / "terminal/.venv/Scripts/python.exe"
WORKFLOW = REPO / "tools/workflow/workflow.py"
SESSION = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-25_session/upstream-merge-tool")
TASK_ID = "CANARY-001"
ARCHIVE_COMMIT = "301eda3ba"
MAIN_COMMIT = "996eb9195"


def run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, cwd=REPO, text=True, encoding="utf-8", errors="replace", capture_output=True)


def sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def final_metrics(path: pathlib.Path) -> tuple[float, float]:
    text = path.read_text(encoding="utf-8", errors="replace")
    matches = re.findall(r"d in \d+ ms \(([\d.]+) tok/s\), \d+ generated in \d+ ms \(([\d.]+) tok/s\)", text)
    if not matches:
        raise ValueError(f"нет финальной metrics-строки: {path}")
    pp, tg = matches[-1]
    return float(pp), float(tg)


def prompt_tokens(path: pathlib.Path) -> int:
    text = path.read_text(encoding="utf-8", errors="replace")
    match = re.search(r"reading the prompt: ([\d,]+) tokens", text)
    if not match:
        raise ValueError(f"нет prompt_tokens: {path}")
    return int(match.group(1).replace(",", ""))


def main() -> int:
    checks: list[dict[str, object]] = []

    def check(name: str, condition: bool, detail: object = "") -> None:
        checks.append({"name": name, "ok": bool(condition), "detail": detail})

    state = json.loads((REPO / "docs/workflow/state.json").read_text(encoding="utf-8"))
    task = state["tasks"][TASK_ID]
    check("gate", task["gate"] == "CLEANUP", task["gate"])
    check("integration", task["integration"].get("verdict") == "ARCHIVED", task["integration"])
    check("review", task["review"].get("verdict") == "CODE_APPROVED", task["review"].get("verdict"))
    check("criteria", all(task["review"].get("criteria", {}).get(f"C{i}") is True for i in range(1, 11)))

    for name, item in task["artifacts"].items():
        path = REPO / item["path"]
        actual = sha256(path) if path.is_file() else None
        check(f"artifact:{name}", actual == item["sha256"], {"path": item["path"], "sha256": actual})

    fast = task["metrics"]["32k"]
    check("fast:runs", len(fast["runs"]) >= 3, len(fast["runs"]))
    check("fast:groups", sum(r["readWindows"] == 1 for r in fast["runs"]) >= 3 and sum(r["readWindows"] == 2 for r in fast["runs"]) >= 3)
    for index, item in enumerate(fast["runs"], 1):
        path = pathlib.Path(item["log"])
        try:
            pp, tg = final_metrics(path)
            ok = path.is_file() and item["rc"] == 0 and abs(pp - item["pp"]) < 0.05 and abs(tg - item["tg"]) < 0.05
            detail = {"log": str(path), "pp": pp, "tg": tg}
        except Exception as exc:
            ok, detail = False, str(exc)
        check(f"fast:raw:{index}", ok, detail)

    for window in ("160k", "200k"):
        full = task["metrics"][window]
        check(f"full:{window}:decision", full["decision"] == "no_change", full["decision"])
        check(f"full:{window}:single", len(full["runs"]) == 1 and full["runs"][0]["window"] == window)
        check(f"full:{window}:baseline", full["baseline"]["window"] == window and full["baseline"]["profile"] == full["profile"])
        item = full["runs"][0]
        path = pathlib.Path(item["log"])
        try:
            pp, tg = final_metrics(path)
            prompt = prompt_tokens(path)
            ok = item["rc"] == 0 and abs(pp - item["pp"]) < 0.05 and abs(tg - item["tg"]) < 0.05 and prompt == item["promptTokens"]
            detail = {"log": str(path), "pp": pp, "tg": tg, "promptTokens": prompt}
        except Exception as exc:
            ok, detail = False, str(exc)
        check(f"full:{window}:raw", ok, detail)

    events = [json.loads(line) for line in (REPO / "docs/workflow/events.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    transitions = [(e.get("from"), e.get("to")) for e in events if e.get("event") == "transition"]
    check("events:archive", ("G5", "ARCHIVED") in transitions)
    check("events:cleanup", ("ARCHIVED", "CLEANUP") in transitions)
    check("events:repair", any(e.get("event") == "integration-repair" for e in events))

    result = run(str(PYTHON), "-X", "utf8", str(WORKFLOW), "validate", "--task-id", TASK_ID)
    check("workflow:validate", result.returncode == 0, result.stdout + result.stderr)

    remote = run("git", "ls-remote", "--heads", "origin", "task/CANARY-001")
    check("branch:remote", remote.returncode == 0 and remote.stdout.startswith(ARCHIVE_COMMIT), remote.stdout.strip())
    local = run("git", "branch", "--list", "task/CANARY-001")
    check("branch:local-removed", local.stdout.strip() == "", local.stdout.strip())
    worktrees = run("git", "worktree", "list")
    check("worktree:removed", "workflow-canary-001" not in worktrees.stdout and not pathlib.Path("E:/tmp/workflow-canary-001").exists(), worktrees.stdout.strip())

    status = run("git", "status", "--porcelain")
    check("main:clean", status.stdout.strip() == "", status.stdout.strip())
    head = run("git", "rev-parse", "HEAD").stdout.strip()
    upstream = run("git", "rev-parse", "origin/main").stdout.strip()
    check("main:commit", head.startswith(MAIN_COMMIT), head)
    check("main:pushed", head == upstream, {"HEAD": head, "origin/main": upstream})
    check("lock:absent", not (REPO / "docs/workflow/locks/global.lock").exists())
    check("msg:archive", any(SESSION.glob(f"msg-{ARCHIVE_COMMIT}*.txt")))
    check("msg:main", any(SESSION.glob(f"msg-{MAIN_COMMIT}*.txt")))

    passed = sum(1 for item in checks if item["ok"])
    report = {
        "taskId": TASK_ID,
        "date": "2026-11-25",
        "passed": passed,
        "total": len(checks),
        "ok": passed == len(checks),
        "checks": checks,
    }
    json_path = SESSION / "workflow-v3-final-audit.json"
    md_path = SESSION / "workflow-v3-final-audit.md"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = [
        "# Workflow v3 final audit — CANARY-001",
        "",
        f"- verdict: {'PASS' if report['ok'] else 'FAIL'}",
        f"- checks: {passed}/{len(checks)}",
        "- gate: CLEANUP",
        "- integration: ARCHIVED",
        "- archive commit: 301eda3ba",
        "- main commit: 996eb9195",
        "",
        "| Check | Result | Detail |",
        "|---|---|---|",
    ]
    for item in checks:
        detail = str(item["detail"]).replace("|", "\\|").replace("\n", " ")
        lines.append(f"| {item['name']} | {'PASS' if item['ok'] else 'FAIL'} | {detail} |")
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"ok": report["ok"], "passed": passed, "total": len(checks), "json": str(json_path), "md": str(md_path)}, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
