#!/usr/bin/env python3
from __future__ import annotations

import json
import pathlib

OUT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-25_session/upstream-2af30cca")
TASK = pathlib.Path(r"E:/tmp/workflow-upstream-2af30cca/docs/workflow/tasks/UPSTREAM-2AF30CCA")
OURS = "996eb9195b1790f954dd48f50be27893cae93937"
UPSTREAM = "2af30ccaa0729177c4725ee2073f72bf550e2f86"
MERGE_BASE = "d46f5f268f8ed797e83a5c63a69bffbd7a581cf6"
M = "cc5f3e668ed66cba6cc862ab10e1b6ebc569c2b1"
COMMITS = {
    "C1": "ce67d696cef760f462518bc63623d27bd43b6523",
    "C2": "d484ccdeb4193c82188ae745b13f36e37ed6257b",
    "C3": "194b68c7c247a8fba8664d3d55ac196184a1c99f",
    "C4": "b1c2c937753cfd2e4c88c9cea93721ac6b41d500",
    "C5": "9ec1982ff3a75e2b5698fefc83af77a8973b71c0",
    "M": M,
}
EVIDENCE_ROOT = "docs/workflow/tasks/UPSTREAM-2AF30CCA/evidence"
ALGORITHMS = {
    "release-version-bump": ("Control 0.1.67 / Terminal 0.2.21; app и engine packages 0.2.21/0.1.67.", "Control 0.1.68 / Terminal 0.2.21.1; app и engine packages остаются 0.2.21/0.1.67."),
    "setup-install-folder": ("Первый config/run script пишется без предварительного создания install folder.", "Создаются STRATA_INSTALL_DIR, parent write_config и home() до первой атомарной записи."),
    "setup-hip-ram-slack": ("HIP card+RAM план не получает дополнительного RAM cap slack.", "Для HIP card+RAM/no SSD добавляется max(0.75 GiB, 5% expert GiB), ограниченный свободной RAM."),
    "hip-kv-window-choice": ("HIP planner считает полный context и прежний KV type.", "HIP planner считает min(context,32768) и выбранный fp8/fp16; non-HIP не меняется."),
    "qwen36-catalog-preserve": ("Fork catalog содержит IQ4_XS-KAT и IQ4_XS-Huihui.", "Upstream catalog не содержит эти две fork-модели."),
    "expert-build-preserve": ("Fork сохраняет STRATA_Q6K_EXPERTS, STRATA_NATIVE_EXPERTS и q36_expert_info_test.", "Upstream delta меняет только version line и не заменяет expert build contracts."),
    "fork-planner-base": ("Fork сохраняет VRAM_SAFETY_GB, KV_CARD_HEADROOM_GB и FREE_RAM_MARGIN_GB.", "Upstream добавляет HIP_KV_WINDOW_TOKENS и HIP KV choice, не меняя fork constants."),
    "packaging-fork-notes": ("Fork packaging README сохраняет собственные разделы.", "Upstream обновляет version line Control 0.1.68 / Terminal 0.2.21.1."),
    "upstream-tests": ("Fork сохраняет существующие setup/planner/version/release tests.", "Upstream добавляет regression coverage для install folder, HIP RAM slack, HIP KV window/type и release manifest."),
    "qwen35-no-delta": ("qwen35 tree зафиксирован на ours 996eb9195.", "qwen35 tree на upstream 2af30cca не отличается; candidate обязан быть побитово равен ours."),
}


def ev(artifact: str) -> dict[str, str]:
    return {"category": "route", "artifact": artifact, "status": "passed", "revision": M}


def main() -> int:
    matrix = json.loads((TASK / "merge-matrix.json").read_text(encoding="utf-8"))
    anchors = json.loads((TASK / "anchor-evidence.json").read_text(encoding="utf-8"))
    anchor_by_id = {row["id"]: row for row in anchors["rows"]}
    rows = []
    for item in matrix["rows"]:
        anchor = anchor_by_id[item["id"]]
        commit = COMMITS[item["commitRefPlan"]]
        ours_loc = dict(item["oursAnchor"])
        upstream_loc = dict(item["upstreamAnchor"])
        candidate_loc = dict(anchor["candidateAnchor"])
        candidate_loc["ref"] = M
        numerical = None if item["id"] != "qwen35-no-delta" else {"metric": "qwen35 tree", "kind": "exact", "limit": 0, "unit": "bytes"}
        rows.append({
            "id": item["id"],
            "oursAnchor": item["oursAnchor"]["symbol"],
            "upstreamAnchor": item["upstreamAnchor"]["symbol"],
            "anchorLocations": {"ours": ours_loc, "upstream": upstream_loc},
            "anchorStatus": "adapted" if item["decision"] == "upstream" else "preserved",
            "anchorMethod": {"method": "symbol-search", "command": ["git", "grep", "-n", "-F", item["oursAnchor"]["symbol"], M, "--", item["oursAnchor"]["path"]]},
            "anchorEvidence": [ev(f"{EVIDENCE_ROOT}/candidate-anchor-audit.txt")],
            "upstreamStatus": "full" if item["decision"] == "upstream" else "partial",
            "oursAlgorithm": ALGORITHMS[item["id"]][0],
            "upstreamAlgorithm": ALGORITHMS[item["id"]][1],
            "contract": {
                "ours": item["reason"],
                "upstream": item["reason"],
                "equivalence": "bit-exact" if item["id"] == "qwen35-no-delta" else "compatible",
                "numericalTolerance": numerical,
                "determinism": "preserved",
                "boundaryBehavior": "Upstream tests и существующие fork tests должны сохранить граничные случаи.",
                "errorBehavior": "Ошибки setup/planner остаются в существующих upstream/fork путях; скрытого fallback не добавляется.",
                "sessionSemantics": "KV layout, MTP, copy_session и session lifetime не меняются.",
            },
            "route": {
                "ours": item["reason"],
                "upstream": item["reason"],
                "candidate": f"Reviewed content commit {commit}; merge ancestry зафиксирован в {M}.",
                "gate": "Статические якоря и predicted/candidate tree; runtime tests выполняет A после N review.",
                "dispatch": "Без нового runtime dispatch.",
                "fallback": "Существующие setup/planner и engine fallback пути сохраняются.",
                "defaultFlags": "Без изменений.",
                "target": "Terminal/Control packaging; CUDA поведение сохраняется, HIP fixes применяются только к HIP.",
                "verified": False,
                "evidence": [ev(f"{EVIDENCE_ROOT}/candidate-anchor-audit.txt")],
            },
            "invariants": [{"id": f"{item['id']}-invariant", "statement": item["reason"], "ours": "preserved", "upstream": "preserved", "candidate": "preserved", "changed": False, "evidence": [ev(f"{EVIDENCE_ROOT}/predicted-tree-audit.txt")]}],
            "resources": {"measurementStatus": "not-measured", "ours": {}, "upstream": {}, "candidate": {}, "comparison": "Performance/resources измеряются A после N review на 32k/160k/200k.", "evidence": []},
            "coverage": {
                "status": "declared",
                "ours": {"models": ["KAT IQ4_XS", "Huihui IQ4_XS"], "backends": ["CUDA", "HIP"], "formats": ["GGUF"], "flags": [], "edgeCases": ["install-folder-missing", "hip-kv-choice", "hip-ram-cap"]},
                "upstream": {"models": ["Terminal/Control"], "backends": ["HIP"], "formats": ["release-metadata"], "flags": [], "edgeCases": ["install-folder-missing", "hip-kv-choice", "hip-ram-cap"]},
                "candidate": {"models": ["KAT IQ4_XS", "Huihui IQ4_XS"], "backends": ["CUDA", "HIP"], "formats": ["GGUF"], "flags": [], "edgeCases": ["install-folder-missing", "hip-kv-choice", "hip-ram-cap"]},
                "gaps": ["Runtime GPU acceptance после N review"],
                "evidence": [],
            },
            "compatibility": {"ours": ["CUDA planner", "qwen36 catalog", "expert build options"], "upstream": ["HIP fixes", "version metadata"], "candidate": ["CUDA planner", "qwen36 catalog", "expert build options", "HIP fixes", "version metadata"], "assessment": "compatible", "conditions": ["Сохранить fork defaults; HIP changes только для HIP."], "evidence": []},
            "adaptationCost": {"changedFiles": len(item["files"]), "conflictZones": 0, "effort": "low", "reversible": True, "nextMergeRisk": "low", "rationale": "Upstream delta изолирован; content commits сохраняют наши якоря."},
            "reworkEffect": "same",
            "decision": item["decision"],
            "reason": item["reason"],
            "evidence": [ev(f"{EVIDENCE_ROOT}/candidate-anchor-audit.txt"), ev(f"{EVIDENCE_ROOT}/predicted-tree-audit.txt")],
            "commitRef": commit,
        })
    plan = {
        "version": 1,
        "oursRef": OURS,
        "upstreamRef": UPSTREAM,
        "candidateRef": M,
        "decision": "upstream",
        "rationale": "Принять upstream Control/Terminal hotfix `2af30cca` поверх форка: content commits C1..C5, merge commit M с ancestry ours/upstream и деревом C5; qwen35 и fork defaults сохранены. N review и runtime acceptance pending.",
        "matrix": rows,
        "invariantsChanged": [],
        "evidence": {key: {"status": "not-run", "reason": "pending A acceptance", "details": "Выполняется после независимого N review."} for key in ["build", "tests", "correctness", "quality", "route", "fallback", "backends", "architectureReview", "benchmarksResources", "implementationCombinations", "targetCoverage", "regression", "bisect", "rollback"]},
        "checks": [],
        "warningAcknowledgments": [],
        "thresholds": {"maxChangedFiles": 60, "maxChangedLines": 3000, "maxIfdefAdded": 25, "maxInvariantsChanged": 1},
        "architectureReview": {"status": "pending", "scope": [row["id"] for row in rows], "author": "A", "alternatives": [], "verdict": "pending"},
        "acceptance": {"status": "pending", "gateResult": "not-run", "candidateCommitRef": M, "notes": "Provisional plan для D1; независимый N review и A acceptance выполняются после candidate package."},
    }
    path = OUT / "provisional-merge-plan.json"
    path.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    conflicts = OUT / "conflict-decisions.json"
    conflicts.write_text(json.dumps({"conflicts": [], "additionalAdaptations": []}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "plan": str(path), "rows": len(rows), "candidateRef": M}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
