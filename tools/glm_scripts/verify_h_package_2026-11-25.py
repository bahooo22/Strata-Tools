#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
import pathlib
import subprocess

WORKTREE = pathlib.Path(r"E:/tmp/workflow-upstream-2af30cca")
TASK = WORKTREE / "docs/workflow/tasks/UPSTREAM-2AF30CCA"
OUT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-25_session/upstream-2af30cca")
PYTHON = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/terminal/.venv/Scripts/python.exe")
LEAKCHECK = pathlib.Path(r"E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py")
PATCH_SHA = "4126c26b1b4ca775b118ee15cd234ac5664dfb2917df9361a32eb8c25eead760"


def sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(argv: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, cwd=WORKTREE, text=True, encoding="utf-8", errors="replace", capture_output=True)


def main() -> int:
    checks = []
    index = json.loads((TASK / "evidence-index.json").read_text(encoding="utf-8"))
    for item in index["files"]:
        path = TASK / item["path"]
        actual_sha = sha(path) if path.is_file() else None
        actual_bytes = path.stat().st_size if path.is_file() else None
        checks.append({"name": f"sha:{item['path']}", "ok": actual_sha == item["sha256"] and actual_bytes == item["bytes"], "sha256": actual_sha, "bytes": actual_bytes})
    checks.append({"name": "sha:PATCH.diff", "ok": sha(TASK / "PATCH.diff") == PATCH_SHA, "sha256": sha(TASK / "PATCH.diff")})
    checks.append({"name": "planSha", "ok": sha(TASK / "PLAN.md") == index["planSha256"]})
    checks.append({"name": "matrixSha", "ok": sha(TASK / "anchor-matrix-draft.json") == index["matrixSha256"]})
    expected = {item["path"] for item in index["files"]} | {"PATCH.diff", "evidence-index.json"}
    actual = {path.relative_to(TASK).as_posix() for path in TASK.rglob("*") if path.is_file()}
    checks.append({"name": "file-set", "ok": actual == expected, "missing": sorted(expected - actual), "extra": sorted(actual - expected)})
    for path in sorted(TASK.rglob("*.json")):
        try:
            json.loads(path.read_text(encoding="utf-8"))
            ok, detail = True, "json-ok"
        except Exception as exc:
            ok, detail = False, str(exc)
        checks.append({"name": f"json:{path.relative_to(TASK)}", "ok": ok, "detail": detail})
    for args, name in [(["git", "apply", "--check", "--cached", str(TASK / "PATCH.diff")], "apply-check"), (["git", "apply", "--check", "--reverse", str(TASK / "PATCH.diff")], "apply-reverse-check")]:
        result = run(args)
        checks.append({"name": name, "ok": result.returncode == 0, "rc": result.returncode, "output": result.stdout + result.stderr})
    files = [str(path) for path in sorted(TASK.rglob("*")) if path.is_file() and path.suffix != ".diff"]
    leak = run([str(PYTHON), "-X", "utf8", str(LEAKCHECK), "--prose", *files])
    (OUT / "h-package-leakcheck.log").write_text(leak.stdout + leak.stderr, encoding="utf-8")
    checks.append({"name": "leakcheck", "ok": leak.returncode == 0, "rc": leak.returncode})
    status = run(["git", "status", "--porcelain"])
    status_lines = [line for line in status.stdout.splitlines() if line.strip()]
    checks.append({"name": "git-status", "ok": len(status_lines) == 1 and status_lines[0].lower().startswith("?? docs/workflow/tasks/upstream-2af30cca"), "output": status.stdout.strip()})
    report = {"ok": all(item["ok"] for item in checks), "checks": checks, "fileCount": len(actual)}
    (OUT / "h-package-verification.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": report["ok"], "checks": len(checks), "files": len(actual)}, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
