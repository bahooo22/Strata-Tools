#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
import pathlib
import shutil
import subprocess

TASK = pathlib.Path(r"E:/tmp/workflow-q35-route-selector")
CANDIDATE = pathlib.Path(r"E:/tmp/workflow-q35-route-selector-candidate")
OUT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-25_session/optimization-workflows")
REPORT = OUT / "Q35-ROUTE-SELECTOR-h-package-report.json"
TASK_ID = "Q35-ROUTE-SELECTOR"
BASE = "65cf2573de2cefddc0adb82613f1a7c5b8043189"


def sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=CANDIDATE, text=True, encoding="utf-8", errors="replace", capture_output=True)


def main() -> int:
    head = git(["rev-parse", "HEAD"]).stdout.strip()
    status = git(["status", "--porcelain"]).stdout.strip()
    if head != BASE or status:
        raise RuntimeError(f"candidate должен быть чистым base {BASE}: head={head}, status={status!r}")
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    source_dir = TASK / "docs/workflow/tasks" / TASK_ID
    target_dir = CANDIDATE / "docs/workflow/tasks" / TASK_ID
    archive_dir = OUT / "Q35-ROUTE-SELECTOR-h-package"
    archive_dir.mkdir(parents=True, exist_ok=True)
    copied = []
    for item in report["files"]:
        source = source_dir / item["path"]
        if not source.is_file() or sha(source) != item["sha256"]:
            raise RuntimeError(f"H package hash mismatch: {item['path']}")
        for destination in (target_dir / item["path"], archive_dir / item["path"]):
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, destination)
        copied.append({"path": item["path"], "sha256": item["sha256"], "ok": sha(target_dir / item["path"]) == item["sha256"]})
    idea = target_dir / "TASK_IDEA.md"
    text = idea.read_text(encoding="utf-8").replace("`91120267f0d55da976cce99aa464cd2bf9b6b164`", f"`{BASE}`").replace("`task/Q35-ROUTE-SELECTOR`", "`cand/Q35-ROUTE-SELECTOR`")
    idea.write_text(text, encoding="utf-8")
    applied = git(["apply", "docs/workflow/tasks/Q35-ROUTE-SELECTOR/PATCH.diff"])
    if applied.returncode != 0:
        raise RuntimeError(applied.stdout + applied.stderr)
    diff = git(["diff", "--stat"]).stdout.strip()
    result = {"ok": all(item["ok"] for item in copied), "base": BASE, "head": head, "copied": copied, "applied": True, "diffStat": diff, "stage2Implemented": False}
    (OUT / "Q35-ROUTE-SELECTOR-candidate-preparation.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": result["ok"], "copied": len(copied), "applied": True, "diffStat": diff}, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
