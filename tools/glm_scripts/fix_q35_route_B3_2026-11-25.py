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
D3 = "004b23d2331db74ac7b88b5a8ff59ce28e111403"
LABEL = "C1+D2"


def sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=CANDIDATE, text=True, encoding="utf-8", check=True, capture_output=True).stdout.strip()
    if head != D3:
        raise RuntimeError(f"ожидался D3 {D3}, получен {head}")
    anchor_path = TASK / "anchor-evidence.json"
    anchor = json.loads(anchor_path.read_text(encoding="utf-8"))
    anchor["historicalCandidateRef"] = "8a7a7615fcdf32b0a2049d2b4ca5e19f9c1c52b1"
    anchor["candidateRef"] = LABEL
    anchor["candidateRefPolicy"] = "Стабильный content-label; фактический review tip передаётся в N request отдельно."
    anchor_path.write_text(json.dumps(anchor, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    manifest_path = TASK / "candidate-manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["candidate"] = LABEL
    manifest["docsCommit"] = "D2"
    manifest["metadataWrapper"] = "D3+"
    manifest["candidateRefPolicy"] = anchor["candidateRefPolicy"]
    manifest["review"]["note"] = "B3 исправлен стабильным content-label C1+D2; повторный N review pending"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (TASK / "DECISION_RECORD.md").write_text("# DECISION_RECORD\n\n- decision: `STAGE1_APPROVED`\n- reason: пользователь утвердил manual selector с замерами; auto-policy остаётся отдельным Stage 2.\n- evidence: H package 9/9, C1 `0c3da4e785327e110899005f976ab37b9b923cd3`, docs content D2, metadata wrappers D3+.\n- review: N R_DOC B1/B2 закрыты; B3 исправлен стабильным content-label `C1+D2`.\n- next: повторный N review, затем tests/build/GPU и manual route matrix.\n", encoding="utf-8")
    shutil.copyfile(OUT / "N-Q35-ROUTE-SELECTOR-rereview.md", TASK / "evidence/N-review-R_DOC-B3.md")
    shutil.copyfile(OUT / "N-Q35-ROUTE-SELECTOR-rereview.json", TASK / "evidence/N-review-R_DOC-B3.json")
    files = []
    for path in sorted(TASK.rglob("*")):
        if not path.is_file() or path.name in {"evidence-index.json", "PATCH.diff"}:
            continue
        files.append({"path": path.relative_to(TASK).as_posix(), "bytes": path.stat().st_size, "sha256": sha(path)})
    index = {"taskId": "Q35-ROUTE-SELECTOR", "base": "65cf2573de2cefddc0adb82613f1a7c5b8043189", "candidate": LABEL, "stage": "C1+D2+metadata", "files": files, "patch": {"path": "PATCH.diff", "note": "Historical H proposed patch; code applied in C1."}}
    (TASK / "evidence-index.json").write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report = {"ok": True, "d3": D3, "candidateLabel": LABEL, "indexedFiles": len(files), "codeDiff": ""}
    (OUT / "Q35-ROUTE-SELECTOR-D4-preparation.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
