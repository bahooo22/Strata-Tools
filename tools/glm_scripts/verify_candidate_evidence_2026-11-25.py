#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
import pathlib
import subprocess

CANDIDATE = pathlib.Path(r"E:/tmp/workflow-upstream-2af30cca-candidate")
TASK = CANDIDATE / "docs/workflow/tasks/UPSTREAM-2AF30CCA"
OUT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-25_session/upstream-2af30cca")
PYTHON = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/terminal/.venv/Scripts/python.exe")
LEAKCHECK = pathlib.Path(r"E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py")
M = "cc5f3e668ed66cba6cc862ab10e1b6ebc569c2b1"
D1 = "c8c939c05a4ef26de6daf55ec27c1677e97b916a"


def sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(argv: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, cwd=CANDIDATE, text=True, encoding="utf-8", errors="replace", capture_output=True)


def main() -> int:
    checks = []
    index = json.loads((TASK / "evidence-index.json").read_text(encoding="utf-8"))
    for item in index["files"]:
        path = TASK / item["path"]
        checks.append({"name": f"sha:{item['path']}", "ok": path.is_file() and sha(path) == item["sha256"] and path.stat().st_size == item["bytes"]})
    for path in sorted(TASK.rglob("*.json")):
        try:
            json.loads(path.read_text(encoding="utf-8"))
            ok, detail = True, "json-ok"
        except Exception as exc:
            ok, detail = False, str(exc)
        checks.append({"name": f"json:{path.relative_to(TASK)}", "ok": ok, "detail": detail})
    files = [str(path) for path in sorted(TASK.rglob("*")) if path.is_file()]
    leak = run([str(PYTHON), "-X", "utf8", str(LEAKCHECK), "--prose", *files])
    (OUT / "D2-leakcheck.log").write_text(leak.stdout + leak.stderr, encoding="utf-8")
    checks.append({"name": "leakcheck", "ok": leak.returncode == 0, "rc": leak.returncode})
    diff_check = run(["git", "diff", "--check"])
    checks.append({"name": "diff-check", "ok": diff_check.returncode == 0, "output": diff_check.stdout + diff_check.stderr})
    status = run(["git", "status", "--porcelain"]).stdout.splitlines()
    changed = [line[3:] for line in status]
    checks.append({"name": "only-task-dir", "ok": bool(changed) and all(path.startswith("docs/workflow/tasks/UPSTREAM-2AF30CCA/") for path in changed), "files": changed})
    qwen = run(["git", "diff", "--exit-code", "996eb9195b1790f954dd48f50be27893cae93937", M, "--", "engine/src/qwen35", "engine/include/strata/qwen35"])
    checks.append({"name": "qwen35-unchanged", "ok": qwen.returncode == 0})
    status = run(["git", "status", "--porcelain"]).stdout.splitlines()
    checks.append({"name": "git-status", "ok": bool(status) and all(line[3:].startswith("docs/workflow/tasks/UPSTREAM-2AF30CCA/") for line in status), "status": status})
    report = {"ok": all(item["ok"] for item in checks), "checks": checks, "indexedFiles": len(index["files"])}
    (OUT / "D2-verification.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": report["ok"], "checks": len(checks), "indexedFiles": report["indexedFiles"]}, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
