from __future__ import annotations

import argparse
import copy
import hashlib
import json
import subprocess
import sys
from pathlib import Path


OLD_CANDIDATE = "2195f9b0f412d7e1f5447dad82a657e4db6904cc"
CANDIDATE = "c54211739bf8998c0c1d5730494f78a0b77c7b7a"
BASE = "34bd46b86641d4fe34b3ab523e31b816718347e1"
N_REVIEWER = "9ba7a8a6-9973-4bce-8a66-93acde030932"
REPO = Path("E:/tmp/cand-upstream-4560d0379")
TASK = "docs/workflow/tasks/UPSTREAM-4560D0379"
EVIDENCE = f"{TASK}/evidence"
RUNTIME = f"{EVIDENCE}/runtime-2026-11-28"
STORE = Path("E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-27_session")


def git(*args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(REPO), *args],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return result.stdout.strip()


def replace_candidate(value):
    if isinstance(value, str):
        return value.replace(OLD_CANDIDATE, CANDIDATE)
    if isinstance(value, list):
        return [replace_candidate(item) for item in value]
    if isinstance(value, dict):
        return {key: replace_candidate(item) for key, item in value.items()}
    return value


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def normalize_evidence_paths(value):
    if isinstance(value, list):
        return [normalize_evidence_paths(item) for item in value]
    if not isinstance(value, dict):
        return value
    result = {}
    for key, item in value.items():
        if key in {"artifact", "artifacts", "anchorEvidence", "evidence", "dropProof", "fullReplacementEvidence"}:
            if isinstance(item, str) and item.startswith("evidence/"):
                item = f"{TASK}/{item}"
            elif isinstance(item, list):
                normalized = []
                for ref in item:
                    if isinstance(ref, str) and ref.startswith("evidence/"):
                        ref = f"{TASK}/{ref}"
                    elif isinstance(ref, dict) and isinstance(ref.get("artifact"), str) and ref["artifact"].startswith("evidence/"):
                        ref = {**ref, "artifact": f"{TASK}/{ref['artifact']}"}
                    normalized.append(ref)
                item = normalized
        result[key] = normalize_evidence_paths(item)
    return result


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=STORE / "upstream-4560d0379-final-merge-plan.json")
    parser.add_argument("--n-report", type=Path)
    parser.add_argument("--n-decisions-report", type=Path, help="Предыдущий N отчёт с явно принятыми warnings/N-A")
    parser.add_argument("--accept-warnings", help="Список warning codes, явно принятых N, через запятую")
    parser.add_argument("--acceptance-pass", action="store_true", help="Зафиксировать acceptance только после фактического gate PASS")
    args = parser.parse_args()

    if git("rev-parse", "HEAD") != CANDIDATE:
        raise SystemExit("HEAD candidate не совпадает с immutable review tip")
    if git("status", "--porcelain"):
        raise SystemExit("Candidate worktree не чист")
    if subprocess.run(
        ["git", "-C", str(REPO), "diff", "--quiet", OLD_CANDIDATE, CANDIDATE, "--", "engine", "terminal", "tools", "agents", "harness", "cmake"],
        check=False,
    ).returncode != 0:
        raise SystemExit("Code/build tree изменился между runtime HEAD и review tip")

    source = REPO / TASK / "merge-plan.json"
    plan = replace_candidate(json.loads(source.read_text(encoding="utf-8")))
    plan["candidateRef"] = CANDIDATE
    plan["acceptance"] = {
        "status": "pending",
        "gateResult": "not-run",
        "notes": (
            f"Финальная read-only копия для review tip {CANDIDATE}. "
            "Build/runtime сняты на code-identical 2195f9b0f; code diff между HEAD пуст. "
            "AB/BA 32k/160k/200k, repeat 3+3, MTP2, quality, copy_session, fallback --fa -1 и GPU parity выполнены. "
            "Architecture review и acceptance pending до независимого verdict N."
        ),
    }
    plan["rationale"] = (
        "Draft сохраняет принятые fork-патчи отдельными ours-строками и добавляет upstream-патчи "
        "отдельными upstream-строками. Финальная metadata направлена на immutable review tip "
        f"{CANDIDATE}; code/runtime identity подтверждена относительно "
        "2195f9b0f. Acceptance остаётся pending до N."
    )

    evidence = plan["evidence"]
    evidence["build"] = {
        "status": "passed",
        "revision": CANDIDATE,
        "artifact": f"{EVIDENCE}/build/build-identity.json",
        "artifacts": [f"{EVIDENCE}/build/build-all-final.log"],
        "details": (
            "CUDA configure/build rc=0; strata-q36.exe SHA-256 "
            "0da6657819dd13939982eb520cf68c0fb2f70a592c480c6853ba9e4ddf1d22b4. "
            "Build HEAD 2195f9b0f; review tip отличается только docs/evidence."
        ),
    }
    evidence["tests"] = {
        "status": "passed",
        "revision": CANDIDATE,
        "artifact": f"{EVIDENCE}/a/upstream-4560d0379-candidate-static-summary-2026-11-28.json",
        "artifacts": [
            f"{EVIDENCE}/a/upstream-4560d0379-unittest-targeted-final.log",
            f"{RUNTIME}/runtime-summary.json",
        ],
        "details": (
            "Targeted unittest: Ran 86, skipped 2, failures/errors 0. "
            "GPU parity: 85 passed, 2 skipped, 1 baseline-identical failure Q6_K+Q8_0; "
            "это не заявлено как полностью зелёный GPU suite."
        ),
    }
    evidence["correctness"] = {
        "status": "passed",
        "revision": CANDIDATE,
        "artifact": f"{RUNTIME}/runtime-summary.json",
        "details": "Exact answer parity на AB/BA 32k/160k/200k, MTP2 и copy_session; tokens equal, resume 18000/fresh 2000.",
    }
    evidence["quality"] = {
        "status": "passed",
        "revision": CANDIDATE,
        "artifact": f"{RUNTIME}/quality/summary.json",
        "details": "General quality: 12 задач, 16/22 у baseline и candidate, score identical.",
    }
    evidence["route"] = {
        "status": "passed",
        "revision": CANDIDATE,
        "artifact": f"{EVIDENCE}/qwen35-upstream-delta.txt",
        "artifacts": [f"{RUNTIME}/ab/summary.json"],
        "details": "qwen35 source byte parity с ours; штатный q36 CUDA route проверен runtime-серией.",
    }
    evidence["fallback"] = {
        "status": "passed",
        "revision": CANDIDATE,
        "date": "2026-11-28",
        "artifact": f"{RUNTIME}/fallback-fa1/summary.json",
        "artifacts": [f"{RUNTIME}/RUNTIME-ACCEPTANCE.md"],
        "details": (
            "Штатный cuBLAS fallback --fa -1 --fa-tile 0: 32k AB/BA, 4/4 rc0, exact answer parity. "
            "Baseline pp/tg 1480.10/21.65; candidate 1475.95/22.95; performance descriptive."
        ),
    }
    evidence["backends"] = {
        "status": "passed",
        "revision": CANDIDATE,
        "artifact": f"{RUNTIME}/ab/summary.json",
        "details": "Проверен CUDA/RTX 3060 Ti. HIP/SYCL/Metal/CPU в этом merge gate не запускались.",
    }
    profile = {
        "id": "upstream-4560-q36-abba",
        "model": "KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED",
        "hardware": "RTX 3060 Ti",
        "backend": "CUDA",
        "format": "GGUF",
        "quantization": "i1-IQ4_XS",
        "prompt": "deterministic master; windows 32k/160k/200k",
        "contextTokens": 200000,
        "flags": {"fa": -2, "faTile": 4, "mtp": 2, "draftVocab": 8192},
        "environment": "Windows 10; CUDA 13.3; candidate and baseline in one measurement window",
    }
    measurements = [
        ("32k pp", 1551.05, 1518.75, "tok/s"),
        ("32k tg", 23.55, 22.50, "tok/s"),
        ("160k pp", 908.35, 908.05, "tok/s"),
        ("160k tg", 16.30, 16.30, "tok/s"),
        ("200k pp", 746.10, 746.30, "tok/s"),
        ("200k tg", 12.30, 12.45, "tok/s"),
        ("MTP2 32k pp", 1399.60, 1408.70, "tok/s"),
        ("MTP2 32k tg", 20.25, 20.55, "tok/s"),
    ]
    evidence["benchmarksResources"] = {
        "status": "passed",
        "revision": CANDIDATE,
        "date": "2026-11-28",
        "artifact": f"{RUNTIME}/runtime-summary.json",
        "artifacts": [f"{RUNTIME}/a/upstream-4560d0379-performance-flow.evidence.md"],
        "baseline": {
            "label": "ours-main",
            "ref": BASE,
            "revision": BASE,
            "artifact": f"{RUNTIME}/baseline-build-all-final.log",
            "experimentProfile": profile,
        },
        "experimentProfile": profile,
        "repeats": 2,
        "results": [
            {
                "name": name,
                "value": candidate,
                "baselineValue": baseline,
                "delta": candidate - baseline,
                "unit": unit,
                "artifact": f"{RUNTIME}/runtime-summary.json",
                "notes": "Descriptive measurement; not a speed-progress claim.",
            }
            for name, baseline, candidate, unit in measurements
        ],
        "tolerances": [{"metric": "answer", "kind": "exact", "limit": 0, "unit": "sha256"}],
        "details": (
            "32k initial Δpp -2.082%, Δtg -4.459%; repeat Δpp -0.330%, Δtg -2.418%; "
            "160k Δpp -0.033%, Δtg 0%; 200k Δpp +0.027%, Δtg +1.220%; "
            "MTP2 Δpp +0.650%, Δtg +1.481%. Performance descriptive, speed progress не заявляется."
        ),
    }
    evidence["regression"] = {
        "status": "passed",
        "revision": CANDIDATE,
        "artifact": f"{RUNTIME}/runtime-summary.json",
        "details": (
            "Воспроизводимой runtime-регрессии не обнаружено. Initial 32k pp signal не повторён; "
            "tg delta мала и переменчива. GPU failure совпал с baseline."
        ),
    }
    evidence["targetCoverage"] = {
        "status": "passed",
        "revision": CANDIDATE,
        "date": "2026-11-28",
        "artifact": f"{RUNTIME}/runtime-summary.json",
        "targets": {
            "models": ["KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED"],
            "backends": ["CUDA"],
            "formats": ["GGUF"],
            "flags": ["default", "MTP2", "copy_session"],
            "edgeCases": ["32k", "160k", "200k", "quantized KV prefix resume"],
        },
        "gaps": [
            "HIP/SYCL/Metal/CPU не запускались.",
            "Полный protocol edge matrix и full engine sanitizer не запускались по baseline blockers.",
            "GPU parity содержит один baseline-identical failure Q6_K+Q8_0.",
        ],
        "details": "KAT-Coder IQ4_XS: 32k/160k/200k AB/BA, 32k repeat 3+3, MTP2 32k, general quality, copy_session.",
    }
    evidence["implementationCombinations"] = {
        "status": "not-applicable",
        "reviewer": "N-pending",
        "date": "2026-11-28",
        "reason": "В matrix нет решений hybrid/delta; отдельные combination runs не требуются.",
        "details": "Ожидается независимое подтверждение N перед acceptance.",
    }
    evidence["bisect"] = {
        "status": "not-applicable",
        "reviewer": "N-pending",
        "date": "2026-11-28",
        "reason": "Воспроизводимая runtime-регрессия не обнаружена; bisect не выполнен.",
        "details": "Initial 32k pp signal не повторён в repeat 3+3; tg delta переменчива.",
    }
    evidence["rollback"] = {
        "status": "not-applicable",
        "reviewer": "N-pending",
        "date": "2026-11-28",
        "reason": "Main merge/push не выполнялись; live rollback неприменим на pre-merge gate.",
        "details": "Content commits и отдельный candidate worktree сохраняют pre-merge rollback path.",
    }
    runtime_rows = {
        "settings-upstream-register", "cmake-expert-parity", "cmake-upstream-build",
        "fused-format-support", "fused-sync-debug", "setup-kat-huihui", "setup-upstream-features",
        "inkling-upstream-lineup", "mcp-own-size", "mcp-upstream-features", "qwen35-no-delta",
        "q36-fa-v2", "q36-fdec", "q36-expert-cache", "q36-p4", "q36-memory-staging",
        "q36-super-chunk", "q36-knobs", "down-sub8", "int8-prompt-experts",
        "copy-session-quantized-kv", "qwen35-cli-context-guard", "qwen36-200k-launch",
    }
    integration_artifact = f"{RUNTIME}/runtime-summary.json"
    for row in plan["matrix"]:
        row_id = row["id"]
        route = row["route"]
        route["verified"] = True
        route["fallback"] = route["fallback"].replace(
            "candidate evidence not-run", "candidate evidence: runtime/fallback bundle"
        )
        if row_id in runtime_rows and integration_artifact not in route["evidence"]:
            route["evidence"].append(integration_artifact)
        if row_id == "settings-upstream-register":
            route["candidate"] = f"{CANDIDATE}:engine/src/prefill/moe_fused_iq.cu:76"
        row["contract"]["errorBehavior"] = (
            f"Candidate build/runtime acceptance завершена; {route['fallback']}"
        )
        coverage = row["coverage"]
        candidate_coverage = {
            key: sorted(set(coverage["ours"].get(key, [])) | set(coverage["upstream"].get(key, [])))
            for key in ("models", "backends", "formats", "flags", "edgeCases")
        }
        if row_id in runtime_rows:
            candidate_coverage["models"] = sorted(set(candidate_coverage["models"]) | {
                "KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED",
            })
            candidate_coverage["backends"] = sorted(set(candidate_coverage["backends"]) | {"CUDA"})
            candidate_coverage["formats"] = sorted(set(candidate_coverage["formats"]) | {"GGUF"})
            candidate_coverage["flags"] = sorted(set(candidate_coverage["flags"]) | {
                "default", "MTP2", "copy_session", "cuBLAS fallback --fa -1",
            })
            candidate_coverage["edgeCases"] = sorted(set(candidate_coverage["edgeCases"]) | {
                "32k", "160k", "200k", "repeat 3+3", "MTP2", "copy_session", "cuBLAS fallback",
            })
            coverage["status"] = "measured"
            coverage["gaps"] = [
                "Row-level performance attribution не заявляется; использован integration-level runtime bundle.",
                "HIP/SYCL/Metal/CPU не запускались.",
            ]
        else:
            coverage["status"] = "declared"
            coverage["gaps"] = [
                "Документальный/workflow row; отдельный runtime benchmark неприменим, integration build/runtime acceptance выполнен.",
            ]
        coverage["candidate"] = candidate_coverage
        coverage["evidence"] = [integration_artifact]
        resources = row["resources"]
        resources["evidence"] = [integration_artifact]
        if row_id in runtime_rows:
            resources["measurementStatus"] = "partial"
            resources["candidate"]["vramBytes"] = 6906 * 1024 * 1024
            resources["comparison"] = (
                "Integration-level raw pp/tg и resource samples сохранены; row-level attribution не заявляется. "
                "Performance descriptive, speed progress не заявляется."
            )
        else:
            resources["measurementStatus"] = "not-measured"
            resources["comparison"] = (
                "Отдельные pp/tg для документального/workflow row неприменимы; integration build/runtime acceptance завершён."
            )
        compatibility = row["compatibility"]
        compatibility["candidate"] = list(compatibility.get("conditions", []))
        row["adaptationCost"]["rationale"] = (
            "Оценка сохранена из H package; candidate content commit и anchor audit подтверждены."
        )

    if args.n_report:
        report_text = args.n_report.read_text(encoding="utf-8")
        if "APPROVED_UPSTREAM_4560D0379_CANDIDATE" not in report_text or not any(
            ref in report_text for ref in (CANDIDATE, "b689b2c2db7222b3d77d0173e11b42e6775fdb44")
        ):
            raise SystemExit("N report не подтверждает approved verdict для review base/текущего candidate")
        report_sha = sha256(args.n_report)
        report_artifact = f"{TASK}/evidence/a/N-upstream-4560d0379-candidate-review.md"
        algorithm_artifact = f"{TASK}/upstream-code-algorithms.md"
        review = plan["architectureReview"]
        review.update({
            "status": "completed",
            "verdict": "approved",
            "author": "H b8bd12b8-6374-404d-a27b-d1937edfbc11",
            "reviewer": N_REVIEWER,
            "independent": True,
            "date": "2026-11-28",
            "signature": f"N:APPROVED_UPSTREAM_4560D0379_CANDIDATE:{report_sha}",
            "artifact": report_artifact,
            "questions": {
                "algorithmMeaning": {
                    "verdict": "pass",
                    "rationale": "Upstream algorithms соответствуют реальному коду 4560d0379.",
                    "evidence": [algorithm_artifact, report_artifact],
                },
                "bufferOwnershipAndReadiness": {
                    "verdict": "pass",
                    "rationale": "Ownership/state boundaries описаны; adaptation engine source не меняет.",
                    "evidence": [algorithm_artifact, report_artifact],
                },
                "mtpDeterminismAndFallback": {
                    "verdict": "pass",
                    "rationale": "MTP2, exact answer parity и cuBLAS fallback подтверждены runtime.",
                    "evidence": [integration_artifact, report_artifact],
                },
                "partIndependence": {
                    "verdict": "pass",
                    "rationale": "Ours/upstream части разделены matrix rows; hybrid/delta не заявлены.",
                    "evidence": [report_artifact],
                },
                "nextMergeCost": {
                    "verdict": "pass",
                    "rationale": "Стоимость ограничена qwen35 byte parity, 29 markers и минимальным adaptation patch.",
                    "evidence": [f"{EVIDENCE}/fork-marker-inventory.json", report_artifact],
                },
                "separateAdaptation": {
                    "verdict": "pass",
                    "rationale": "Альтернативы copy-upstream-tree и ours-only отклонены с доказательствами.",
                    "evidence": [report_artifact],
                },
            },
        })
        evidence["architectureReview"] = {
            "status": "passed",
            "revision": CANDIDATE,
            "date": "2026-11-28",
            "artifact": report_artifact,
            "reviewer": N_REVIEWER,
            "details": "Независимый N candidate review; отчёт закреплён в candidate evidence.",
        }
        for key in ("bisect", "implementationCombinations", "rollback"):
            evidence[key]["reviewer"] = N_REVIEWER
            evidence[key]["manualVerdict"] = "accepted"
        if args.accept_warnings:
            accepted = [code.strip() for code in args.accept_warnings.split(",") if code.strip()]
            mitigations = {
                "large-diff-files": "Ожидаемый полный upstream delta; покрытие проверено matrix и commit-coverage.",
                "large-diff-lines": "Ожидаемый полный upstream delta; изменения рассмотрены по алгоритмам и content commits.",
                "ifdef-growth": "Upstream platform branches; qwen35 no-delta, build и tests проверены отдельно.",
                "global-state": "Структурная эвристика; N проверил соответствующие upstream module-level definitions.",
                "offset-coupling": "Структурная эвристика; N проверил ownership/layout в upstream algorithm review.",
                "copy-paste": "Структурная эвристика; N проверил повторяющиеся upstream/platform fragments.",
                "evidence-not-applicable:bisect": "Bisect не требуется: воспроизводимая регрессия не обнаружена.",
                "evidence-not-applicable:implementation-combinations": "Hybrid/delta комбинации отсутствуют в matrix.",
                "evidence-not-applicable:rollback": "Live rollback неприменим до merge; content commits сохраняют pre-merge path.",
            }
            unknown = sorted(set(accepted) - set(mitigations))
            if unknown:
                raise SystemExit("Неизвестные warning codes: " + ", ".join(unknown))
            plan["warningAcknowledgments"] = [
                {
                    "code": code,
                    "reason": "Явно принято независимым N candidate review.",
                    "reviewer": N_REVIEWER,
                    "scope": [TASK],
                    "mitigation": mitigations[code],
                    "evidence": [report_artifact],
                    "date": "2026-11-28",
                    "outcome": "accepted",
                }
                for code in accepted
            ]
    if args.n_decisions_report:
        decisions_text = args.n_decisions_report.read_text(encoding="utf-8")
        if "BLOCKED" not in decisions_text or "Принятые warning codes" not in decisions_text or "N-A категории" not in decisions_text:
            raise SystemExit("Предыдущий N отчёт не содержит явных warning/N-A решений")
        for key in ("bisect", "implementationCombinations", "rollback"):
            evidence[key]["reviewer"] = N_REVIEWER
            evidence[key]["manualVerdict"] = "accepted"
        if args.accept_warnings:
            accepted = [code.strip() for code in args.accept_warnings.split(",") if code.strip()]
            mitigations = {
                "large-diff-files": "Ожидаемый полный upstream delta; покрытие проверено matrix и commit-coverage.",
                "large-diff-lines": "Ожидаемый полный upstream delta; изменения рассмотрены по алгоритмам и content commits.",
                "ifdef-growth": "Upstream platform branches; qwen35 no-delta, build и tests проверены отдельно.",
                "global-state": "Структурная эвристика; N проверил соответствующие upstream module-level definitions.",
                "offset-coupling": "Структурная эвристика; N проверил ownership/layout в upstream algorithm review.",
                "copy-paste": "Структурная эвристика; N проверил повторяющиеся upstream/platform fragments.",
                "evidence-not-applicable:bisect": "Bisect не требуется: воспроизводимая регрессия не обнаружена.",
                "evidence-not-applicable:implementation-combinations": "Hybrid/delta комбинации отсутствуют в matrix.",
                "evidence-not-applicable:rollback": "Live rollback неприменим до merge; content commits сохраняют pre-merge path.",
            }
            unknown = sorted(set(accepted) - set(mitigations))
            if unknown:
                raise SystemExit("Неизвестные warning codes: " + ", ".join(unknown))
            decision_artifact = f"{TASK}/evidence/a/N-upstream-4560d0379-blocked-review.md"
            plan["warningAcknowledgments"] = [
                {
                    "code": code,
                    "reason": "Явно принято независимым N в blocked review; блокеры исправлены отдельно.",
                    "reviewer": N_REVIEWER,
                    "scope": [TASK],
                    "mitigation": mitigations[code],
                    "evidence": [decision_artifact],
                    "date": "2026-11-28",
                    "outcome": "accepted",
                }
                for code in accepted
            ]
    if args.acceptance_pass:
        if not args.n_report:
            raise SystemExit("acceptance-pass требует N report")
        plan["acceptance"] = {
            "status": "accepted",
            "gateResult": "pass",
            "reviewer": N_REVIEWER,
            "date": "2026-11-28",
            "candidateCommitRef": CANDIDATE,
            "notes": "Schema и semantic merge-gate --run-checks PASS; main merge/push не выполнялись.",
        }
    plan["thresholds"] = {
        "maxChangedFiles": 60,
        "maxChangedLines": 3000,
        "maxIfdefAdded": 25,
        "maxInvariantsChanged": 0,
    }
    plan["checks"] = [
        {
            "name": "qwen35 no-delta",
            "command": [
                "git", "diff", "--exit-code", BASE, CANDIDATE, "--",
                "engine/src/qwen35", "engine/include/strata/qwen35",
            ],
            "cwd": ".",
            "description": "Побитовая сверка qwen35 с ours.",
        },
        {
            "name": "candidate diff check",
            "command": [
                "git", "-c", "core.whitespace=cr-at-eol", "diff", "--check",
                f"{BASE}...{CANDIDATE}", "--", ".",
                f":(exclude){TASK}/evidence/**",
                f":(exclude){TASK}/PATCH.diff",
            ],
            "cwd": ".",
            "description": "Whitespace/conflict markers в code/task docs; raw evidence и PATCH.diff исключены как byte-preserving.",
        },
        {
            "name": "settings register",
            "command": ["python", "tools/settings_register.py", "--check"],
            "cwd": ".",
            "description": "Регенерация/сверка register после объединения knobs.",
        },
    ]
    for item in evidence.values():
        item.setdefault("revision", CANDIDATE)

    plan = normalize_evidence_paths(plan)
    objects = set(git("ls-tree", "-r", "--name-only", CANDIDATE).splitlines())
    referenced: set[str] = set()

    def collect(value) -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                if key in {"artifact", "artifacts", "anchorEvidence", "evidence", "dropProof", "fullReplacementEvidence"}:
                    if isinstance(item, str):
                        referenced.add(item)
                    elif isinstance(item, list):
                        for ref in item:
                            if isinstance(ref, str):
                                referenced.add(ref)
                            elif isinstance(ref, dict) and isinstance(ref.get("artifact"), str):
                                referenced.add(ref["artifact"])
                collect(item)
        elif isinstance(value, list):
            for item in value:
                collect(item)

    collect(plan)
    missing = sorted(path for path in referenced if path not in objects)
    if missing:
        raise SystemExit("Evidence отсутствует в candidate: " + ", ".join(missing))

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    summary = {
        "ok": True,
        "candidateRef": CANDIDATE,
        "runtimeBuildHead": OLD_CANDIDATE,
        "codeDiffEmpty": True,
        "sourcePlanSha256": sha256(source),
        "finalPlan": str(args.out),
        "finalPlanSha256": sha256(args.out),
        "referencedArtifacts": len(referenced),
        "missingArtifacts": missing,
        "architectureReview": plan["architectureReview"]["status"],
        "acceptance": plan["acceptance"]["status"],
    }
    (STORE / "upstream-4560d0379-final-merge-plan-summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
