#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
import pathlib
import shutil
import subprocess

CANDIDATE = pathlib.Path(r"E:/tmp/workflow-upstream-2af30cca-candidate")
TASK = CANDIDATE / "docs/workflow/tasks/UPSTREAM-2AF30CCA"
OUT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-25_session/upstream-2af30cca")
M = "cc5f3e668ed66cba6cc862ab10e1b6ebc569c2b1"
D2 = "033ee300a2fdefb66fab56e0a877baf0afb90abd"
OURS = "996eb9195b1790f954dd48f50be27893cae93937"


def sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(argv: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, cwd=CANDIDATE, text=True, encoding="utf-8", errors="replace", capture_output=True)


def main() -> int:
    shutil.copyfile(OUT / "provisional-merge-plan.json", TASK / "evidence/provisional-merge-plan.json")
    manifest_path = TASK / "candidate-manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["finalTip"] = "D3"
    manifest["review"] = {"verdict": "R_DOC", "reportSha256": sha(TASK / "REVIEW_REPORT.md"), "note": "D3 fixes semantic algorithm evidence; repeat N review required"}
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    plan = json.loads((TASK / "evidence/provisional-merge-plan.json").read_text(encoding="utf-8"))
    pairs = [{"id": row["id"], "distinct": row["oursAlgorithm"] != row["upstreamAlgorithm"]} for row in plan["matrix"]]
    code_diff = run(["git", "diff", "--name-only", M, "--", "engine", "terminal", "tools"])
    qwen_diff = run(["git", "diff", "--exit-code", OURS, "--", "engine/src/qwen35", "engine/include/strata/qwen35"])
    files = []
    for path in sorted(TASK.rglob("*")):
        if not path.is_file() or path.name in {"evidence-index.json", "PATCH.diff"}:
            continue
        files.append({"path": path.relative_to(TASK).as_posix(), "bytes": path.stat().st_size, "sha256": sha(path)})
    index = {"taskId": "UPSTREAM-2AF30CCA", "baseSha": OURS, "upstream": "2af30ccaa0729177c4725ee2073f72bf550e2f86", "candidateCodeRef": M, "docsRef": "c8c939c05a4ef26de6daf55ec27c1677e97b916a", "evidenceRef": D2, "finalTip": "D3", "planSha256": sha(TASK / "PLAN.md"), "matrixSha256": sha(TASK / "anchor-matrix-draft.json"), "files": files, "patch": {"path": "PATCH.diff", "note": "Historical H aggregate additions diff; excluded from index to avoid circular dependency."}}
    (TASK / "evidence-index.json").write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report = {"ok": all(item["distinct"] for item in pairs) and not code_diff.stdout.strip() and qwen_diff.returncode == 0, "algorithmPairs": pairs, "codeDiff": code_diff.stdout.strip(), "qwen35DiffRc": qwen_diff.returncode, "indexedFiles": len(files)}
    (OUT / "D3-verification.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
