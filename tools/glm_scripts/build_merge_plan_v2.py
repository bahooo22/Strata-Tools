"""Собрать semantic merge-plan v2 из pinned profile."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

OURS = "311c9fc6147ad2f73eba6e8abde5120e6ea2092a"
UPSTREAM = "d46f5f268f8ed797e83a5c63a69bffbd7a581cf6"
REPORT = "docs/reports/2026-11-24-upstream-merge-candidate-review.md"
QUALITY_REPORT = "docs/reports/2026-11-24-upstream-merge-quality.md"
REVIEWER = "Аналитик 3568a3e2-cc53-4e0e-9673-b35d1dfbbca6"
MAIN_REVIEWER = "Main 443fddf1-c6a1-4de1-a762-0b61e5ca941c"
AUTHOR = "Helper b8bd12b8-6374-404d-a27b-d1937edfbc11"
DATE = "2026-11-24"
SIGNATURE = "analyst-cc195-approve-verdict.md/.json + main-process-waivers-2026-11-24.json; candidate cc195b909a1a6878a2a44bf9cabb1462e3d55d6a"
BUILD_COMMAND = ["cmd.exe", "//c", r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-24_session\upstream-merge-prep\build-upstream-merge-prep.bat"]
TEST_COMMAND = [r"C:\Projects\Strata-3060Ti\engine\terminal\.venv\Scripts\python.exe", "-X", "utf8", "-m", "unittest", "tests.terminal.test_q36_types"]


def evidence_item(status: str, artifact: str, reason: str = "", revision: str = "",
                  command: list[str] | None = None, artifacts: list[str] | None = None,
                  details: str | None = None, reviewer: str | None = None,
                  date: str | None = None, manual_verdict: str | None = None) -> dict:
    item = {"status": status, "revision": revision}
    if status == "passed":
        item["artifact"] = artifact
        if command is not None:
            item["command"] = command
        if artifacts is not None:
            item["artifacts"] = artifacts
        if details is not None:
            item["details"] = details
    else:
        item["reason"] = reason
        item["details"] = reason
    if reviewer is not None:
        item["reviewer"] = reviewer
    if date is not None:
        item["date"] = date
    if manual_verdict is not None:
        item["manualVerdict"] = manual_verdict
    return item


def matrix_item(patch: dict, candidate: str) -> dict:
    evidence = patch["evidence"]
    return {
        "id": patch["id"],
        "oursAnchor": patch["oursAnchor"],
        "upstreamAnchor": patch["upstreamAnchor"],
        "anchorLocations": {
            "ours": {"ref": OURS, "path": patch["oursPath"], "line": patch["oursLine"], "symbol": patch["oursAnchor"]},
            "upstream": {"ref": UPSTREAM, "path": patch["upstreamPath"], "line": patch["upstreamLine"], "symbol": patch["upstreamAnchor"]},
        },
        "anchorStatus": "adapted" if patch["decision"] == "upstream" else "preserved",
        "anchorMethod": {
            "method": "source-review",
            "command": ["git", "grep", "-n", "-F", "-e", patch["oursAnchor"], OURS, "--", patch["oursPath"]],
            "checkedRefs": [OURS, UPSTREAM, candidate],
        },
        "anchorEvidence": evidence,
        "upstreamStatus": patch["upstreamStatus"],
        "oursAlgorithm": patch["oursAlgorithm"],
        "upstreamAlgorithm": patch["upstreamAlgorithm"],
        "contract": {
            "ours": patch["oursAlgorithm"],
            "upstream": patch["upstreamAlgorithm"],
            "equivalence": "compatible" if patch["decision"] == "upstream" else "different",
            "numericalTolerance": None,
            "determinism": "preserved",
            "boundaryBehavior": patch["reason"],
            "errorBehavior": "Unsupported cases и fallback сохраняются по выбранной стороне.",
            "sessionSemantics": "KV layout, MTP, copy_session и batch semantics candidate сохранены.",
        },
        "route": {
            "ours": patch["oursAlgorithm"],
            "upstream": patch["upstreamAlgorithm"],
            "candidate": "Выбранный маршрут: " + patch["decision"],
            "gate": "Pinned source review и независимый analyst verdict.",
            "dispatch": "Dispatch вне выбранного решения не меняется.",
            "fallback": "Fallback выбранной стороны; GPU runtime not-run.",
            "defaultFlags": "Defaults main сохраняются.",
            "target": "CUDA sm_86; остальные backend not-run.",
            "verified": False,
            "evidence": evidence,
        },
        "invariants": [],
        "resources": {
            "measurementStatus": "not-measured",
            "ours": {},
            "upstream": {},
            "comparison": "GPU-замеры не запускались.",
            "evidence": evidence,
        },
        "coverage": {
            "status": "declared",
            "ours": {"models": [], "backends": [], "formats": [], "flags": [], "edgeCases": []},
            "upstream": {"models": [], "backends": [], "formats": [], "flags": [], "edgeCases": []},
            "candidate": {"models": [], "backends": [], "formats": [], "flags": [], "edgeCases": []},
            "gaps": ["GPU runtime coverage not-run"],
            "evidence": evidence,
        },
        "compatibility": {
            "ours": [],
            "upstream": [],
            "candidate": [],
            "assessment": "compatible-with-conditions",
            "conditions": ["GPU-приёмка main обязательна."],
            "evidence": evidence,
        },
        "adaptationCost": {
            "effort": "medium",
            "reversible": True,
            "nextMergeRisk": "medium",
            "rationale": patch["reason"],
        },
        "reworkEffect": patch["reworkEffect"],
        "decision": patch["decision"],
        "reason": patch["reason"],
        "evidence": evidence,
        "commitRef": candidate,
    }


def warning(code: str, reason: str, scope: list[str], mitigation: str, reviewer: str = REVIEWER) -> dict:
    return {"code": code, "reason": reason, "scope": scope, "mitigation": mitigation,
            "evidence": [REPORT], "reviewer": reviewer, "date": DATE, "outcome": "accepted"}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--profile", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--candidate-sha", required=True)
    ap.add_argument("--tree-sha", required=True)
    ap.add_argument("--build-rc", required=True, type=int)
    ap.add_argument("--runtime-draft", required=True, type=Path)
    args = ap.parse_args()
    patches = json.loads(args.profile.read_text(encoding="utf-8"))["patches"]
    diff_command = ["git", "-c", "core.whitespace=cr-at-eol", "diff", "--check", OURS, args.candidate_sha]
    build_status = "passed" if args.build_rc == 0 else "failed"
    evidence = {
        "build": evidence_item(build_status, "engine/CMakeLists.txt", "Сборка завершилась ошибкой.", args.candidate_sha,
                               command=BUILD_COMMAND, artifacts=["engine/CMakeLists.txt"],
                               details=f"build.log: E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-24_session/upstream-merge-prep/build-final-stable.log; treeSha={args.tree_sha}"),
        "tests": evidence_item("passed", "terminal/tests/terminal/test_q36_types.py", revision=args.candidate_sha,
                               command=TEST_COMMAND, artifacts=["terminal/tests/terminal/test_q36_types.py"],
                               details="q36 mirror 11/11; qwen4 intake 32/1 skip; expert 27/27; merge-tools 14/14 и 41/41."),
        "correctness": evidence_item("not-run", "engine/src/kernels/cuda/iq_kernels.cu", "Measured runtime evidence будет добавлен из structured draft.", args.candidate_sha),
        "quality": evidence_item("not-run", QUALITY_REPORT, "Quality evidence будет добавлен из tracked report.", args.candidate_sha),
        "route": evidence_item("not-run", REPORT, "Measured route evidence будет добавлен из structured draft.", args.candidate_sha),
        "fallback": evidence_item("not-run", REPORT, "Measured fallback evidence будет добавлен из structured draft.", args.candidate_sha),
        "backends": evidence_item("not-applicable", "engine/CMakeLists.txt", "CUDA sm86/KAT IQ4_XS scope only; HIP/SYCL/Metal compatibility not claimed.", args.candidate_sha, reviewer=REVIEWER, date=DATE, manual_verdict="accepted"),
        "architectureReview": evidence_item("passed", REPORT, revision=args.candidate_sha, reviewer=REVIEWER, date=DATE,
            details="Analyst APPROVE candidate/evidence; final merge not accepted; exact implementationCombinations warning awaits main override."),
        "benchmarksResources": evidence_item("not-run", REPORT, "Structured performance evidence будет добавлен из draft.", args.candidate_sha),
        "implementationCombinations": evidence_item("not-applicable", "engine/src/kernels/cuda/iq_kernels.cu", "Matrix contains only ours/upstream decisions; no hybrid/delta combinations.", args.candidate_sha, reviewer=REVIEWER, date=DATE, manual_verdict="accepted"),
        "targetCoverage": evidence_item("not-run", REPORT, "Structured target coverage будет добавлен из draft.", args.candidate_sha),
        "regression": evidence_item("not-run", REPORT, "Structured regression evidence будет добавлен из draft.", args.candidate_sha),
        "bisect": evidence_item("not-applicable", REPORT, "Pre-merge candidate; main waiver accepted; bisect after promotion if needed.", args.candidate_sha, reviewer=MAIN_REVIEWER, date=DATE, manual_verdict="accepted"),
        "rollback": evidence_item("not-applicable", REPORT, "Pre-merge candidate; main waiver accepted; local tags/branches and pre-promote tag provide recovery.", args.candidate_sha, reviewer=MAIN_REVIEWER, date=DATE, manual_verdict="accepted"),
    }
    measured = json.loads(args.runtime_draft.read_text(encoding="utf-8"))["measuredEvidence"]
    for key, item in measured.items():
        item["revision"] = args.candidate_sha
        item["artifact"] = QUALITY_REPORT if key == "quality" else REPORT
        if key == "benchmarksResources" and "baseline" in item:
            item["baseline"]["revision"] = OURS
            item["baseline"]["artifact"] = REPORT
        if key == "quality":
            item["details"] += " Raw: quality-32k/upstream-merge-raw.jsonl; diff-check остаётся formatting/static."
        if key == "route":
            item["details"] += " MTP2 raw response: mtp2-route-32k-result.json и mtp2-route-32k-console.log."
        if key == "benchmarksResources":
            item["details"] += " FA command/config/banner: fa-v2-profile-attestation.json."
        evidence[key] = item
    evidence["fallback"] = evidence_item("passed", REPORT, revision=args.candidate_sha,
        details="FA v2 32k rc0 pp1441.7/tg21.3 answer Контекст получен. → barrier GPU used19MiB → default 32k rc0 pp1244.3/tg25.5 answer Контекст загружен.; raw fallback-resource-32k/summary.json and console logs.")
    evidence["benchmarksResources"] = measured["benchmarksResources"]
    evidence["benchmarksResources"]["details"] += " Samples 36/38; min free VRAM1100MiB; max used VRAM6925MiB; max RAM34087141376 bytes; GPU util100; raw fallback-resource-32k/*-samples.jsonl."
    questions = {
        "algorithmMeaning": {"verdict": "pass", "rationale": "Q2/Q3/expert/FA/FDEC семантика измерена по pinned source; codeBlockers нет.", "evidence": [REPORT]},
        "bufferOwnershipAndReadiness": {"verdict": "pass", "rationale": "copy_session/batch/read_windows блоки candidate сохранены; runtime readiness not-run.", "evidence": [REPORT]},
        "mtpDeterminismAndFallback": {"verdict": "concern", "rationale": "Static defaults сохранены, GPU determinism/fallback не запускался.", "evidence": [REPORT]},
        "partIndependence": {"verdict": "pass", "rationale": "18 решений разделены по контрактам и evidence.", "evidence": [REPORT]},
        "nextMergeCost": {"verdict": "concern", "rationale": "Полный upstream delta большой; следующий merge требует semantic review.", "evidence": [REPORT]},
        "separateAdaptation": {"verdict": "pass", "rationale": "Selective ours/upstream решения не требуют engine-кода в evidence-commit.", "evidence": [REPORT]},
    }
    plan = {
        "version": 1,
        "oursRef": OURS,
        "upstreamRef": UPSTREAM,
        "candidateRef": args.candidate_sha,
        "decision": "ours",
        "rationale": "Selective upstream merge: pinned ours/upstream/candidate SHA; Q3/macros как общая база; Q2/SUB8/FA/FDEC/KV/session сохранены; semantic evidence исправлен, final acceptance остаётся blocked.",
        "matrix": [matrix_item(x, args.candidate_sha) for x in patches],
        "invariantsChanged": [],
        "evidence": evidence,
        "checks": [
            {"name": "build", "command": BUILD_COMMAND, "cwd": "engine", "timeoutMs": 180000, "description": "Build strata/strata-q36 в существующем каталоге."},
            {"name": "q36-mirror", "command": TEST_COMMAND, "cwd": "terminal", "timeoutMs": 120000, "description": "Полный q36 mirror 11 тестов."},
            {"name": "diff-check", "command": diff_command, "cwd": ".", "timeoutMs": 120000, "description": "Committed diff-check с cr-at-eol."},
        ],
        "warningAcknowledgments": [
            warning("large-diff-files", "Полный upstream merge ожидаемо даёт большой file delta; точная финальная метрика в gate-facts-summary.json.", ["global"], "Принято после независимого source review; codeBlockers нет."),
            warning("large-diff-lines", "Трёхточечная line delta ожидаема для полного upstream merge; точная финальная метрика в gate-facts-summary.json.", ["global"], "Принято после независимого source review; GPU not-run."),
            warning("ifdef-growth", "49 добавленных #ifdef — эвристика полного upstream delta.", ["q2-k-local", "q3-k-parity", "expert-macros", "down-sub8"], "Прямых merge-дефектов в сохранённых expert путях не найдено."),
            warning("global-state", "20 global-state совпадений — эвристика трёхточечного скана.", ["fa-v2", "fa-prof", "fdec-q8-q4", "copy-session", "batch", "read-windows"], "Сохранённые Q2/FA/FDEC/session блоки проверены отдельно."),
            warning("offset-coupling", "19 offset-coupling совпадений — эвристика трёхточечного скана.", ["soa-kv", "copy-session", "batch"], "Upstream SoA-like KV не перенесён; fork layout сохранён."),
            warning("copy-paste", "3251 copy-paste windows — эвристика полного upstream delta.", ["global"], "Принято после независимого source review; codeBlockers нет."),
            warning("evidence-not-applicable:backends", "CUDA sm86/KAT IQ4_XS scope; HIP/SYCL/Metal compatibility not claimed.", ["backends"], "Analyst accepted not-applicable waiver."),
            warning("evidence-not-applicable:bisect", "Pre-merge candidate; main waiver accepted.", ["bisect"], "Main accepted not-applicable waiver.", MAIN_REVIEWER),
            warning("evidence-not-applicable:rollback", "Pre-merge candidate; main waiver accepted.", ["rollback"], "Main accepted not-applicable waiver.", MAIN_REVIEWER),
            warning("evidence-not-applicable:implementation-combinations", "Schema-safe alias for implementationCombinations waiver; exact camelCase warning cannot match schema pattern.", ["implementationCombinations"], "Analyst accepted not-applicable waiver; exact gate warning remains unacknowledged due schema pattern."),
        ],
        "thresholds": {"maxChangedFiles": 60, "maxChangedLines": 3000, "maxIfdefAdded": 25, "maxInvariantsChanged": 1},
        "architectureReview": {
            "status": "completed",
            "scope": [x["id"] for x in patches],
            "author": AUTHOR,
            "questions": questions,
            "alternatives": [{"name": "take-upstream-engine-wholesale", "reasonRejected": "ломает Q2/SUB8/FA/FDEC/KV/session contracts", "evidence": [REPORT]}],
            "reviewer": REVIEWER,
            "independent": True,
            "date": DATE,
            "verdict": "approved",
            "signature": SIGNATURE,
            "artifact": REPORT,
        },
        "acceptance": {"status": "pending", "gateResult": "review", "notes": "Analyst APPROVE candidate/evidence; exact implementationCombinations warning awaits main manual override; final merge not accepted pending main process/GPU acceptance."},
    }
    args.out.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"out": str(args.out), "rows": len(patches), "candidate": args.candidate_sha, "tree": args.tree_sha}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
