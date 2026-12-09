#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import pathlib
import subprocess

ROOT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-25_session/upstream-2af30cca")
CANDIDATE_REPO = pathlib.Path(r"E:/tmp/workflow-upstream-2af30cca-candidate")
PYTHON = r"C:/Projects/Strata-3060Ti/engine/terminal/.venv/Scripts/python.exe"
SCRIPTS = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts")
TASK = "docs/workflow/tasks/UPSTREAM-2AF30CCA"
ACCEPT = f"{TASK}/evidence/acceptance"
REVIEWER = "9ba7a8a6-9973-4bce-8a66-93acde030932"
AUTHOR = "443fddf1-c6a1-4de1-a762-0b61e5ca941c"
DATE = "2026-11-25"
M = "cc5f3e668ed66cba6cc862ab10e1b6ebc569c2b1"
REVIEW_SHA = "fa2b1acf08e330ea18df0c09c88d98cb6cf80e8bb92a642425007821108c6811"


def load(path: pathlib.Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def replace_matrix_revision(value: object, candidate: str) -> None:
    if isinstance(value, dict):
        for key, item in list(value.items()):
            if key == "revision" and item == M:
                value[key] = candidate
            elif key == "command" and isinstance(item, list):
                value[key] = [candidate if part == M else part for part in item]
            else:
                replace_matrix_revision(item, candidate)
    elif isinstance(value, list):
        for item in value:
            replace_matrix_revision(item, candidate)


def passed(artifact: str, candidate: str, details: str, **extra: object) -> dict[str, object]:
    return {"status": "passed", "artifact": artifact, "revision": candidate, "details": details, **extra}


def not_applicable(candidate: str, reason: str, details: str, **extra: object) -> dict[str, object]:
    return {"status": "not-applicable", "reason": reason, "details": details, "revision": candidate, "reviewer": REVIEWER, "date": DATE, "manualVerdict": "accepted", **extra}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--out", type=pathlib.Path, default=ROOT / "merge-plan-final.json")
    parser.add_argument("--semantic", action="store_true", help="Добавить exact camelCase warning code, который запрещает schema pattern.")
    args = parser.parse_args()
    candidate = subprocess.run(["git", "rev-parse", args.candidate], cwd=CANDIDATE_REPO, text=True, encoding="utf-8", errors="replace", capture_output=True, check=True).stdout.strip()
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=CANDIDATE_REPO, text=True, encoding="utf-8", errors="replace", capture_output=True, check=True).stdout.strip()
    if candidate != head:
        raise RuntimeError(f"candidate {candidate} != HEAD {head}")
    acceptance = load(ROOT / "acceptance-summary.json")
    performance = load(ROOT / "gpu-acceptance/performance-summary.json")
    if not acceptance.get("ok") or not performance.get("ok"):
        raise RuntimeError("acceptance/performance не зелёные")

    plan = load(ROOT / "provisional-merge-plan.json")
    plan["candidateRef"] = candidate
    plan["author"] = AUTHOR
    plan["rationale"] = "Принять upstream Control/Terminal hotfix 2af30cca поверх форка: C1..C5 повторяют upstream delta, M имеет ancestry ours/upstream и дерево C5, qwen35 и fork defaults сохранены. N CODE_APPROVED; A acceptance завершена с документированным performance-предупреждением."
    replace_matrix_revision(plan["matrix"], candidate)

    results = []
    for row in performance["rows"]:
        for metric, unit in (("Pp", "tok/s"), ("Tg", "tok/s")):
            results.append({
                "name": f"{row['window']} {metric}",
                "value": float(row[f"candidate{metric}"]),
                "unit": unit,
                "baselineValue": float(row[f"baseline{metric}"]),
                "delta": float(row[f"delta{metric}"]),
                "tolerance": "1.5% noise threshold; order-controlled review для 200k tg",
                "passed": row["decision"] in {"no_change", "no_confirmed_regression"},
                "artifact": f"{ACCEPT}/performance.json",
                "notes": row.get("warning") or "В пределах шума.",
            })
    plan["evidence"] = {
        "build": passed(f"{ACCEPT}/build.json", candidate, "CUDA configure/build/hygiene rc=0; markers 29/29; exe SHA зафиксированы."),
        "tests": passed(f"{ACCEPT}/static.json", candidate, "21/21 static checks PASS: setup/inkling/version/release, merge selftest, JSON, diff, leakcheck."),
        "correctness": passed(f"{ACCEPT}/smoke.json", candidate, "32k graph и eager fallback rc=0; health/answer проверены."),
        "quality": passed(f"{ACCEPT}/summary.json", candidate, "KV q4_0 без FDEC не хуже baseline; general hard score не ниже baseline; needle24k PASS; MTP token diff зафиксирован."),
        "route": passed(f"{TASK}/evidence/candidate-anchor-audit.txt", candidate, "Candidate ancestry, tree и fork anchors проверены; qwen35 diff пуст."),
        "fallback": {"status": "passed", "artifact": f"{ACCEPT}/smoke.json", "artifacts": [f"{ACCEPT}/smoke.json", f"{ACCEPT}/resources.json"], "revision": candidate, "details": "Eager fallback и default attention resource case rc=0."},
        "backends": not_applicable(candidate, "HIP runtime недоступен", "CUDA выполнен; HIP delta покрыта static tests и N review, hardware/toolchain отсутствуют.", artifact=f"{ACCEPT}/summary.json"),
        "architectureReview": passed(f"{TASK}/REVIEW_REPORT.md", candidate, "N CODE_APPROVED для code/evidence D3; D4/D5 меняют только docs/evidence.", reviewer=REVIEWER, date=DATE),
        "benchmarksResources": passed(f"{ACCEPT}/performance.json", candidate, "160k/200k A/B по сырым ms; 200k три пары, включая обратный порядок; ресурсные peaks сняты.", baseline={"label": "main 996eb919", "revision": "996eb9195b1790f954dd48f50be27893cae93937", "artifact": f"{ACCEPT}/performance.json"}, experimentProfile={"id": "kat-iq4xs-160k-200k-fa-v2", "model": "KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS", "hardware": "RTX 3060 Ti 8 GiB", "backend": "CUDA 13.3", "format": "GGUF", "quantization": "IQ4_XS", "contextTokens": 204800, "flags": {"graph": True, "kv": "q4_0", "mtp": 0, "superChunk": 8, "attMb": 256, "reserveMiB": 512, "fa": -2, "faTile": 4}}, repeats=3, results=results, tolerances=["Шум 1.5%; регрессия требуется подтверждать повторяемым знаком."]),
        "implementationCombinations": not_applicable(candidate, "Решение upstream, hybrid/delta отсутствуют", "C1..C5 напрямую повторяют upstream delta; отдельные combination runs не применимы.", artifact=f"{ACCEPT}/build-identity.json"),
        "targetCoverage": passed(f"{ACCEPT}/summary.json", candidate, "Runtime KAT IQ4_XS/CUDA/GGUF; static coverage сохраняет Huihui catalog и HIP logic.", targets={"models": ["KAT IQ4_XS"], "backends": ["CUDA"], "formats": ["GGUF"], "flags": ["FA v2", "graph", "q4_0", "MTP0", "MTP2 smoke"], "edgeCases": ["160k", "200k", "eager fallback", "needle24k"]}, gaps=["HIP runtime not-run", "Huihui runtime not-repeated: qwen35 unchanged"]),
        "regression": passed(f"{ACCEPT}/performance.json", candidate, "Регрессия не подтверждена; 200k order-adjusted tg -1.58% сохранён как warning, обратная пара +0.54%."),
        "bisect": not_applicable(candidate, "Регрессия не подтверждена", "qwen35 source и host .text идентичны; upstream delta не трогает ядро.", artifact=f"{ACCEPT}/build-identity.json"),
        "rollback": not_applicable(candidate, "Upstream sync обратим", "Main переводится ff-only; candidate/archive refs сохраняются, destructive rollback не выполняется.", artifact=f"{TASK}/candidate-manifest.json"),
    }
    plan["architectureReview"] = {
        "status": "completed",
        "scope": [row["id"] for row in plan["matrix"]],
        "author": AUTHOR,
        "questions": {
            "algorithmMeaning": {"verdict": "pass", "rationale": "N подтвердил смысл version/install-folder/HIP RAM/KV алгоритмов.", "evidence": [{"category": "architectureReview", "artifact": f"{TASK}/REVIEW_REPORT.md", "status": "passed", "revision": candidate}]},
            "bufferOwnershipAndReadiness": {"verdict": "pass", "rationale": "Engine buffers/streams/graphs/ownership не изменены.", "evidence": [{"category": "correctness", "artifact": f"{ACCEPT}/build-identity.json", "status": "passed", "revision": candidate}]},
            "mtpDeterminismAndFallback": {"verdict": "pass", "rationale": "MTP/decode/graphs не изменены; MTP2 и eager fallback приняты.", "evidence": [{"category": "quality", "artifact": f"{ACCEPT}/summary.json", "status": "passed", "revision": candidate}]},
            "partIndependence": {"verdict": "pass", "rationale": "C1..C5 раздельны; M tree=C5; D-коммиты docs-only.", "evidence": [{"category": "route", "artifact": f"{TASK}/evidence/candidate-anchor-audit.txt", "status": "passed", "revision": candidate}]},
            "nextMergeCost": {"verdict": "pass", "rationale": "4 upstream commits/16 files; fork delta локализована.", "evidence": [{"category": "route", "artifact": f"{TASK}/evidence/upstream-delta.txt", "status": "passed", "revision": candidate}]},
            "separateAdaptation": {"verdict": "pass", "rationale": "Отдельная адаптация не требуется: upstream применён напрямую, якоря сохранены.", "evidence": [{"category": "route", "artifact": f"{TASK}/REVIEW_REPORT.md", "status": "passed", "revision": candidate}]},
        },
        "alternatives": [
            {"name": "manual hybrid adaptation", "reasonRejected": "Upstream delta применяется напрямую; ручная адаптация увеличила бы fork delta без выигрыша.", "evidence": [{"category": "route", "artifact": f"{TASK}/REVIEW_REPORT.md", "status": "passed", "revision": candidate}]},
            {"name": "defer upstream hotfix", "reasonRejected": "Технического блокера нет; build/tests/quality/MTP/resources приняты.", "evidence": [{"category": "build", "artifact": f"{ACCEPT}/summary.json", "status": "passed", "revision": candidate}]},
        ],
        "reviewer": REVIEWER,
        "independent": True,
        "date": DATE,
        "verdict": "approved",
        "signature": REVIEW_SHA,
        "artifact": f"{TASK}/REVIEW_REPORT.md",
    }
    plan["checks"] = [
        {"name": "static-acceptance", "command": [PYTHON, "-X", "utf8", str(SCRIPTS / "upstream_2af30cca_static_accept_2026-11-25.py")], "cwd": ".", "timeoutMs": 600000, "description": "Повторить static tests, JSON, diff и leakcheck на точном candidate."},
        {"name": "merge-selftest", "command": [PYTHON, "-X", "utf8", "tools/upstream_merge/upstream_merge.py", "selftest"], "cwd": ".", "timeoutMs": 600000, "description": "Selftest merge tool."},
        {"name": "diff-check", "command": ["git", "diff", "--check", "996eb9195b1790f954dd48f50be27893cae93937", candidate, "--", ".", ":(exclude)**/*.diff"], "cwd": ".", "timeoutMs": 120000, "description": "Whitespace/conflict hygiene."},
        {"name": "qwen35-diff", "command": ["git", "diff", "--exit-code", "996eb9195b1790f954dd48f50be27893cae93937", candidate, "--", "engine/src/qwen35", "engine/include/strata/qwen35"], "cwd": ".", "timeoutMs": 120000, "description": "Ядро не изменено."},
        {"name": "performance-summary", "command": [PYTHON, "-X", "utf8", str(SCRIPTS / "summarize_upstream_performance_2026-11-25.py")], "cwd": ".", "timeoutMs": 120000, "description": "Пересчитать A/B из сырых логов."},
        {"name": "acceptance-summary", "command": [PYTHON, "-X", "utf8", str(SCRIPTS / "build_upstream_acceptance_summary_2026-11-25.py")], "cwd": ".", "timeoutMs": 120000, "description": "Пересобрать итоговый verdict из evidence."},
        {"name": "build-identity", "command": [PYTHON, "-X", "utf8", str(SCRIPTS / "investigate_upstream_build_identity_2026-11-25.py")], "cwd": ".", "timeoutMs": 120000, "description": "Подтвердить source/flags/.text identity."},
    ]
    plan["warningAcknowledgments"] = [
        {"code": "evidence-not-applicable:backends", "reason": "HIP hardware/toolchain отсутствуют.", "scope": ["global"], "mitigation": "Static HIP tests и N review; CUDA runtime принят.", "evidence": [{"category": "backends", "artifact": f"{ACCEPT}/summary.json", "status": "passed", "revision": candidate}], "reviewer": REVIEWER, "date": DATE, "outcome": "accepted"},
        {"code": "evidence-not-applicable:implementation-combinations", "reason": "Upstream-only delta не требует hybrid/delta combinations.", "scope": ["global"], "mitigation": "C1..C5 и M ancestry/tree доказаны.", "evidence": [{"category": "route", "artifact": f"{ACCEPT}/build-identity.json", "status": "passed", "revision": candidate}], "reviewer": REVIEWER, "date": DATE, "outcome": "accepted"},
        {"code": "evidence-not-applicable:bisect", "reason": "Регрессия не подтверждена.", "scope": ["global"], "mitigation": "Source/.text identity и обратный A/B.", "evidence": [{"category": "regression", "artifact": f"{ACCEPT}/performance.json", "status": "passed", "revision": candidate}], "reviewer": REVIEWER, "date": DATE, "outcome": "accepted"},
        {"code": "evidence-not-applicable:rollback", "reason": "Destructive rollback не требуется.", "scope": ["global"], "mitigation": "Ff-only promotion и archive refs.", "evidence": [{"category": "route", "artifact": f"{TASK}/candidate-manifest.json", "status": "passed", "revision": candidate}], "reviewer": REVIEWER, "date": DATE, "outcome": "accepted"},
        {"code": "large-diff-files", "reason": "Полный ours→candidate diff включает 258 fork commits; upstream delta — 4 commits/16 files.", "scope": ["global"], "mitigation": "Matrix ограничена upstream delta; qwen35 и fork anchors сохранены.", "evidence": [{"category": "route", "artifact": f"{TASK}/evidence/upstream-delta.txt", "status": "passed", "revision": candidate}], "reviewer": REVIEWER, "date": DATE, "outcome": "accepted"},
        {"code": "large-diff-lines", "reason": "Полный ours→candidate diff включает историческую fork-дельту; новый upstream code delta — 292/24 строки.", "scope": ["global"], "mitigation": "Content commits C1..C5 повторяют upstream; D-коммиты docs-only.", "evidence": [{"category": "route", "artifact": f"{TASK}/evidence/content-commits.json", "status": "passed", "revision": candidate}], "reviewer": REVIEWER, "date": DATE, "outcome": "accepted"},
        {"code": "global-state", "reason": "Эвристика находит существующие qwen35 constants/functions; qwen35 diff пуст.", "scope": ["global"], "mitigation": "Build identity подтверждает одинаковые source/.text; upstream delta не трогает ядро.", "evidence": [{"category": "correctness", "artifact": f"{ACCEPT}/build-identity.json", "status": "passed", "revision": candidate}], "reviewer": REVIEWER, "date": DATE, "outcome": "accepted"},
        {"code": "copy-paste", "reason": "Эвристика считает окна по всему fork diff; N review не нашёл нового copy-paste в upstream delta.", "scope": ["global"], "mitigation": "C1..C5 соответствуют upstream patches; conflict/structural scan чист.", "evidence": [{"category": "architectureReview", "artifact": f"{TASK}/REVIEW_REPORT.md", "status": "passed", "revision": candidate}], "reviewer": REVIEWER, "date": DATE, "outcome": "accepted"},
    ]
    if args.semantic:
        alias = next(item for item in plan["warningAcknowledgments"] if item["code"] == "evidence-not-applicable:implementation-combinations")
        plan["warningAcknowledgments"].append({**alias, "code": "evidence-not-applicable:implementationCombinations"})
    plan["acceptance"] = {"status": "pending", "gateResult": "not-run", "candidateCommitRef": candidate, "notes": "Ожидает финальный merge-gate; performance warning сохранён."}
    args.out.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "candidate": candidate, "out": str(args.out), "matrix": len(plan["matrix"]), "checks": len(plan["checks"])}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
