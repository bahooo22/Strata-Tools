#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
import pathlib
import subprocess

CANDIDATE = pathlib.Path(r"E:/tmp/workflow-upstream-2af30cca-candidate")
TASK = CANDIDATE / "docs/workflow/tasks/UPSTREAM-2AF30CCA"
OUT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-25_session/upstream-2af30cca")
M = "cc5f3e668ed66cba6cc862ab10e1b6ebc569c2b1"
D3 = "dcb524a6fe06f25fc0ba951d2017bb28ec9d07d1"
OURS = "996eb9195b1790f954dd48f50be27893cae93937"
REVIEW_SHA = "fa2b1acf08e330ea18df0c09c88d98cb6cf80e8bb92a642425007821108c6811"


def sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(argv: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, cwd=CANDIDATE, text=True, encoding="utf-8", errors="replace", capture_output=True)


def main() -> int:
    review = TASK / "REVIEW_REPORT.md"
    if sha(review) != REVIEW_SHA or "- Verdict: `CODE_APPROVED`." not in review.read_text(encoding="utf-8"):
        raise RuntimeError("review report hash/verdict mismatch")
    manifest_path = TASK / "candidate-manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["finalTip"] = "D4"
    manifest["review"] = {"verdict": "CODE_APPROVED", "reviewer": "9ba7a8a6-9973-4bce-8a66-93acde030932", "reportSha256": REVIEW_SHA, "approvedTip": D3, "note": "D4 records approval; code tree unchanged"}
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    files = []
    for path in sorted(TASK.rglob("*")):
        if not path.is_file() or path.name in {"evidence-index.json", "PATCH.diff"}:
            continue
        files.append({"path": path.relative_to(TASK).as_posix(), "bytes": path.stat().st_size, "sha256": sha(path)})
    index = {"taskId": "UPSTREAM-2AF30CCA", "baseSha": OURS, "upstream": "2af30ccaa0729177c4725ee2073f72bf550e2f86", "candidateCodeRef": M, "docsRef": "c8c939c05a4ef26de6daf55ec27c1677e97b916a", "evidenceRef": D3, "finalTip": "D4", "planSha256": sha(TASK / "PLAN.md"), "matrixSha256": sha(TASK / "anchor-matrix-draft.json"), "files": files, "patch": {"path": "PATCH.diff", "note": "Historical H aggregate additions diff; excluded from index to avoid circular dependency."}}
    (TASK / "evidence-index.json").write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    code_diff = run(["git", "diff", "--name-only", M, "--", "engine", "terminal", "tools"])
    report = {"ok": not code_diff.stdout.strip(), "codeDiff": code_diff.stdout.strip(), "indexedFiles": len(files), "reviewSha256": REVIEW_SHA}
    (OUT / "D4-verification.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
