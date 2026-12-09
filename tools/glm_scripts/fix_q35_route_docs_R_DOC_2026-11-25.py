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
BASE = "65cf2573de2cefddc0adb82613f1a7c5b8043189"
D1 = "8a7a7615fcdf32b0a2049d2b4ca5e19f9c1c52b1"
H_BASE = "65a7012e5ab39dff8bbddd0b35de10764269f2b0"


def sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=CANDIDATE, text=True, encoding="utf-8", errors="replace", capture_output=True)


def main() -> int:
    if git(["rev-parse", "HEAD"]).stdout.strip() != D1:
        raise RuntimeError("ожидался D1")
    idea = TASK / "TASK_IDEA.md"
    text = idea.read_text(encoding="utf-8")
    text = text.replace("- expected_effect: оценка +5–15% pp на 160k/200k; приёмка обязана подтвердить ≥5% end-to-end.", "- expected_effect: Stage 1 не заявляет speed progress; Stage 2 auto-policy оценивается в +5–15% pp и должен подтвердить ≥5% end-to-end.")
    text = text.replace("## Приёмка\n\n- KAT IQ4_XS, graph on, q4_0, MTP0, super-chunk8, att256, reserve512, FA v2/tile4.\n- 160k/200k A/B; route counts, outputs, pp/tg, quality/MTP2/resources.\n- Любой выигрыш ниже 5% архивируется.\n", "## Приёмка Stage 1\n\n- Default parity, all-or-nothing capability, stream-order, few-rows fallback.\n- Banner/counters/trace соответствуют фактически выполненной ветке.\n- Synthetic parity, exact greedy/answer, quality/MTP2/sanitizer/resources.\n- Полный raw route matrix для default/fused/int8/grouped; speed progress не заявляется.\n\n## Приёмка Stage 2\n\n- KAT IQ4_XS, graph on, q4_0, MTP0, super-chunk8, att256, reserve512, FA v2/tile4.\n- Auto-policy сравнивается с лучшим Stage 1 manual route и default на 160k/200k.\n- Любой выигрыш ниже 5% архивируется.\n")
    idea.write_text(text, encoding="utf-8")

    plan = TASK / "PLAN.md"
    text = plan.read_text(encoding="utf-8").replace("`awaiting-user-approval`", "`Stage 1 approved; Stage 2 plan-only`")
    text = text.replace(f"- Фактический base: `{H_BASE}`.", f"- Фактический candidate base: `{BASE}`.")
    text = text.replace(f"- `TASK_IDEA.md` содержит старый `base_sha` `91120267f0d55da976cce99aa464cd2bf9b6b164`; package использует base из `h-request.txt`.", f"- Historical H package base: `{H_BASE}`; candidate создан от `{BASE}`. Code C1 применён без изменений.")
    plan.write_text(text, encoding="utf-8")
    for name in ("IMPL_PLAN.md", "DOC_IMPL.md"):
        path = TASK / name
        path.write_text(path.read_text(encoding="utf-8").replace("`awaiting-user-approval`", "`Stage 1 approved; Stage 2 plan-only`"), encoding="utf-8")

    anchor_path = TASK / "anchor-evidence.json"
    anchor = json.loads(anchor_path.read_text(encoding="utf-8"))
    anchor["baseSha"] = BASE
    anchor["candidateRef"] = D1
    anchor["historicalHBase"] = H_BASE
    anchor["verdict"] = "stage1-approved-stage2-plan-only"
    anchor["mainQuestion"] = "Какой минимальный manual selector обеспечивает чистый route matrix и безопасный fallback; затем какой auto-policy даст ≥5% pp против лучшего manual route?"
    for item in anchor["sourceRefs"]:
        if item.get("ref") == H_BASE:
            item["ref"] = BASE
        if item.get("id") == "user-refinement":
            item["path"] = "docs/workflow/tasks/Q35-ROUTE-SELECTOR/evidence/user-refinement.txt"
    anchor["checks"]["taskIdeaBaseShaMismatch"] = False
    anchor["checks"]["candidateBaseMatches"] = True
    anchor_path.write_text(json.dumps(anchor, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    manifest_path = TASK / "candidate-manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["candidate"] = D1
    manifest["docsCommit"] = D1
    manifest["review"] = {"verdict": "R_DOC", "codeStaticallyApproved": True, "reportSha256": sha(OUT / "N-Q35-ROUTE-SELECTOR-review.md"), "note": "D2 исправляет docs/evidence; code C1 не изменён"}
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (TASK / "DECISION_RECORD.md").write_text("# DECISION_RECORD\n\n- decision: `STAGE1_APPROVED`\n- reason: пользователь утвердил manual selector с замерами; auto-policy остаётся отдельным Stage 2.\n- evidence: H package 9/9, C1 `0c3da4e785327e110899005f976ab37b9b923cd3`, D1 `8a7a7615fcdf32b0a2049d2b4ca5e19f9c1c52b1`.\n- review: N `R_DOC` по C6/C7; code C1 статически одобрен. D2 исправляет acceptance/base/status только в docs/evidence.\n- next: повторный N review, затем tests/build/GPU и manual route matrix.\n", encoding="utf-8")
    shutil.copyfile(OUT / "N-Q35-ROUTE-SELECTOR-review.md", TASK / "evidence/N-review-R_DOC.md")
    shutil.copyfile(OUT / "N-Q35-ROUTE-SELECTOR-review.json", TASK / "evidence/N-review-R_DOC.json")
    files = []
    for path in sorted(TASK.rglob("*")):
        if not path.is_file() or path.name in {"evidence-index.json", "PATCH.diff"}:
            continue
        files.append({"path": path.relative_to(TASK).as_posix(), "bytes": path.stat().st_size, "sha256": sha(path)})
    index = {"taskId": "Q35-ROUTE-SELECTOR", "base": BASE, "candidate": D1, "stage": "C1+D1+D2-docs-fix", "files": files, "patch": {"path": "PATCH.diff", "note": "Historical H proposed patch; code applied in C1."}}
    (TASK / "evidence-index.json").write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    code_diff = git(["diff", "--name-only", D1, "--", "engine", "terminal", "tools"]).stdout.strip()
    report = {"ok": not code_diff, "d1": D1, "base": BASE, "indexedFiles": len(files), "codeDiff": code_diff, "fixes": ["C6 Stage 1 acceptance split", "C7 candidate base/status refreshed"]}
    (OUT / "Q35-ROUTE-SELECTOR-D2-preparation.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
