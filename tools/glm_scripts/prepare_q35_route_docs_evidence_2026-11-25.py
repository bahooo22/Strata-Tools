#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
import pathlib
import shutil
import subprocess

CANDIDATE = pathlib.Path(r"E:/tmp/workflow-q35-route-selector-candidate")
TASK = CANDIDATE / "docs/workflow/tasks/Q35-ROUTE-SELECTOR"
OUT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-25_session/optimization-workflows")
C1 = "0c3da4e78"
BASE = "65cf2573de2cefddc0adb82613f1a7c5b8043189"


def sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=CANDIDATE, text=True, encoding="utf-8", errors="replace", capture_output=True)


def main() -> int:
    head = git(["rev-parse", "HEAD"]).stdout.strip()
    if not head.startswith(C1):
        raise RuntimeError(f"HEAD {head} != C1 {C1}")
    evidence = TASK / "evidence"
    evidence.mkdir(parents=True, exist_ok=True)
    copies = [
        (OUT / "Q35-ROUTE-SELECTOR-h-package-report.json", evidence / "h-package-report.json"),
        (OUT / "Q35-ROUTE-SELECTOR-candidate-preparation.json", evidence / "candidate-preparation.json"),
        (OUT / "Q35-ROUTE-SELECTOR-user-refinement.txt", evidence / "user-refinement.txt"),
        (OUT / f"msg-{head}.txt", evidence / f"msg-{head}.txt"),
    ]
    copied = []
    for source, destination in copies:
        if not source.is_file():
            raise RuntimeError(f"нет evidence: {source}")
        shutil.copyfile(source, destination)
        copied.append({"path": destination.relative_to(TASK).as_posix(), "sha256": sha(destination), "ok": sha(source) == sha(destination)})
    (TASK / "DECISION_RECORD.md").write_text("# DECISION_RECORD\n\n- decision: `STAGE1_APPROVED`\n- reason: пользователь утвердил manual selector с замерами; auto-policy остаётся отдельным Stage 2.\n- evidence: H package 9/9, proposed patch применён, C1 `" + head + "`.\n- next: независимый review N, затем tests/build/GPU и manual route matrix.\n", encoding="utf-8")
    manifest = {
        "taskId": "Q35-ROUTE-SELECTOR",
        "base": BASE,
        "candidate": head,
        "codeCommit": head,
        "branch": "cand/Q35-ROUTE-SELECTOR",
        "stage1": {"status": "implemented", "modes": ["default", "fused", "int8", "grouped"], "trace": "STRATA_Q36_ROUTE_TRACE", "fallback": "default"},
        "stage2": {"status": "plan-only", "implemented": False},
        "userApproval": "Stage 1 approved; Stage 2 not approved",
        "hPackageSha256": sha(OUT / "Q35-ROUTE-SELECTOR-h-package-report.json"),
        "testsBuildGpu": "not-run before N review",
    }
    (TASK / "candidate-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    files = []
    for path in sorted(TASK.rglob("*")):
        if not path.is_file() or path.name in {"evidence-index.json", "PATCH.diff"}:
            continue
        files.append({"path": path.relative_to(TASK).as_posix(), "bytes": path.stat().st_size, "sha256": sha(path)})
    index = {"taskId": "Q35-ROUTE-SELECTOR", "base": BASE, "candidate": head, "stage": "C1+D1", "files": files, "patch": {"path": "PATCH.diff", "note": "Historical H proposed patch; code applied in C1."}}
    (TASK / "evidence-index.json").write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    code_diff = git(["diff", "--name-only", BASE, head, "--", "engine", "terminal", "tools"]).stdout.strip()
    report = {"ok": all(item["ok"] for item in copied) and code_diff == "engine/src/qwen35/q36_engine.cu", "head": head, "copied": copied, "indexedFiles": len(files), "codeDiff": code_diff}
    (OUT / "Q35-ROUTE-SELECTOR-D1-preparation.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": report["ok"], "head": head, "copied": len(copied), "indexedFiles": len(files), "codeDiff": code_diff}, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
