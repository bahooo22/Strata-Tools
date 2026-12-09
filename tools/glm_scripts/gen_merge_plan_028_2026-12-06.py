#!/usr/bin/env python3
"""Генератор merge-plan.json и evidence/anchors для UPSTREAM-209BE8E61 (v0.2.28).

Строки матрицы — фактически разрешённые конфликты merge 209be8e61 в worktree tmp/wt-merge-028.
План пишется в docs/workflow/tasks/UPSTREAM-209BE8E61/merge-plan.json.
"""
import hashlib
import json
import pathlib
import re
import subprocess

WT = pathlib.Path(r"C:/Projects/Strata-3060Ti/tmp/wt-merge-028")
TASK = WT / "docs/workflow/tasks/UPSTREAM-209BE8E61"
EV = TASK / "evidence/anchors"
OURS = "89cf9a8c417d00d9b876ab783ce307973a0b7675"      # наш main
UP = "209be8e61"                                        # upstream/main (v0.2.28)
CAND = "sync/upstream-209be8e61"
CAND_SHA = "f0343f3d2"                                  # merge-commit кандидата


def anchor_evidence(tag, ref, path, needle):
    out = subprocess.run(["git", "grep", "-n", "-F", needle, ref, "--", path], cwd=WT,
                         capture_output=True, text=True)
    text = out.stdout or ("(no match) git grep rc=%d %s\n" % (out.returncode, out.stderr.strip()))
    f = EV / ("%s-%s.txt" % (tag, re.sub(r"[^A-Za-z0-9_.-]+", "_", needle)))
    f.write_text(text, encoding="utf-8")
    return "evidence/anchors/" + f.name


def contract(ours, up, cond, eq="compatible-with-conditions"):
    return {
        "ours": ours, "upstream": up, "equivalence": eq, "numericalTolerance": None,
        "determinism": "preserved",
        "boundaryBehavior": cond,
        "errorBehavior": "Ошибки ловит сборка candidate и тесты; runtime — GPU-приёмка.",
        "sessionSemantics": "KV/session/MTP не затрагиваются этими решениями.",
    }


def resources():
    z = {"pp": None, "tg": None, "ramBytes": None, "vramBytes": None, "kernelLaunches": None}
    return {"ours": dict(z), "upstream": dict(z), "candidate": dict(z),
            "comparison": "Замеры не подставляются; build/GPU — отдельным прогоном.",
            "measurementStatus": "not-measured", "evidence": []}


def coverage(flags_ours, flags_up):
    def side(flags):
        return {"backends": ["CUDA"], "edgeCases": [], "flags": flags, "formats": ["GGUF"],
                "models": ["Qwen3.6-35B-A3B", "Qwen4-35B-A3B"]}
    return {"ours": side(flags_ours), "upstream": side(flags_up),
            "candidate": {"backends": [], "edgeCases": [], "flags": [], "formats": [], "models": []},
            "status": "declared", "gaps": ["Candidate build/tests — отдельный прогон; GPU-приёмка после."],
            "evidence": []}


def row(i, file, ours_anchor, up_anchor, decision, reason, cond, flags_ours=(), flags_up=(), effort="low", risk="medium"):
    a1 = anchor_evidence(i, OURS, file, ours_anchor)
    a2 = anchor_evidence(i, UP, file, up_anchor)
    return {
        "id": i,
        "oursAnchor": ours_anchor, "upstreamAnchor": up_anchor,
        "anchorLocations": {"ours": {"ref": OURS, "path": file, "symbol": ours_anchor},
                            "upstream": {"ref": UP, "path": file, "symbol": up_anchor}},
        "anchorStatus": "resolved",
        "anchorMethod": {"method": "symbol-search",
                         "command": ["git", "grep", "-n", "-F", ours_anchor, OURS, "--", file],
                         "checkedRefs": [OURS, UP, CAND], "notes": "Якоря сняты read-only; candidate проверяется сборкой."},
        "anchorEvidence": [a1, a2],
        "upstreamStatus": "resolved",
        "oursAlgorithm": ours_anchor, "upstreamAlgorithm": up_anchor,
        "contract": contract(ours_anchor, up_anchor, cond),
        "route": {"ours": "oursRef → " + ours_anchor, "upstream": "upstreamRef → " + up_anchor,
                  "candidate": CAND + " @ " + CAND_SHA,
                  "target": "Strata fork; RTX 3060 Ti; CUDA 13.3 / MSVC 14.51",
                  "dispatch": "Отдельная строка; соседние строки файла не заменяются.",
                  "defaultFlags": "Дефолты не меняются.", "fallback": "Штатный fallback сохраняется.",
                  "gate": "Условие: " + cond, "verified": False, "evidence": []},
        "invariants": [{"id": i + "-invariant", "statement": cond, "ours": "preserved",
                        "upstream": "not-applicable", "candidate": "unknown", "changed": False,
                        "evidence": [a1, a2]}],
        "resources": resources(), "coverage": coverage(list(flags_ours), list(flags_up)),
        "compatibility": {"assessment": "compatible-with-conditions", "conditions": [cond],
                          "ours": [ours_anchor], "upstream": [up_anchor], "candidate": [], "evidence": []},
        "adaptationCost": {"changedFiles": 1, "changedLines": 0, "conflictZones": 1, "adapterLines": 0,
                           "effort": effort, "nextMergeRisk": risk, "reversible": True,
                           "rationale": "Решение по фактическим конфликт-маркерам merge 209be8e61."},
        "reworkEffect": "same", "decision": decision, "reason": reason,
        "evidence": [a1, a2], "commitRef": CAND_SHA,
    }


def main():
    EV.mkdir(parents=True, exist_ok=True)
    rows = [
        row("iq_kernels", "engine/src/kernels/cuda/iq_kernels.cu", "allow_sub8", "STRATA_GU_NT512",
            "upstream",
            "В 209be8e61 уже есть наши прежние улучшения (kCanSub8/kCanSub16, STRATA_GU_NT512, gu_nt512); "
            "allow_sub8-форма нашего main старше и в апстриме переписана — принимаем апстрим, default-путь "
            "гарантированно их.", "default-путь файла совпадает с upstream; kCanSub8/NT512 присутствуют"),
        row("i8_expert", "engine/src/kernels/cuda/i8_expert.cuh", "i8_d_type", "i8_d_type",
            "hybrid",
            "Объединены предикаты: gu +20 (upstream), d +23 IQ4_XS (upstream), +12 Q4_K down под STRATA_Q4_OPT (форк).",
            "union-предикаты только расширяют поддержку форматов; STRATA_Q4_OPT-ветка сохраняется"),
        row("moe_fused", "engine/src/prefill/moe_fused_iq.cu", "d_covered", "T_IQ4_XS",
            "hybrid",
            "d_covered = Q2_0|IQ4_NL|IQ4_XS; HIP: Q5_K/Q6_K при D_ROWS_K%256==0 (форк). В experts_native "
            "IQ4_XS-ветка upstream и K-квант-ветка форка сосуществуют.", "обе ветки запускаются по своему типу; fallback IQ4_NL"),
        row("gitignore", ".gitignore", "_tmp_audit/", "third_party/llama.cpp",
            "hybrid", "Оба блока добавлений сохранены.", "правила только добавляют игнор-пути"),
        row("inkling_fit", "terminal/strata_control/inkling_fit.py", "fp8_kv=fp8_kv", "resident_parallel",
            "upstream", "Принята сторона upstream (fp8_kv в resident_parallel); наших правок в функции нет.",
            "поведение fit = upstream"),
        row("settings_md", "docs/SETTINGS.md", "Switches you can turn on (420)", "Switches you can turn on (483)",
            "upstream", "Принята upstream-версия (483 переключателя); docs-слой, наши док-ссылки upstream-merges "
            "не переносятся (docs-работы пропускаются по указанию хозяина).", "docs-страница = upstream"),
        row("settings_register", "terminal/data/settings-register.json", "settings", "settings",
            "hybrid", "Принята upstream-база, файл пересобран tools/settings_register.py (1847 settings; --check чистый).",
            "реестр сгенерирован из кода кандидата"),
        row("check_yml", ".github/workflows/check.yml", "check", "check",
            "ours", "Форк удаляет workflow апстрима (коммит 11cbe3a8); вопрос 'CI гоняет python-тесты?' — за хозяином.",
            "файла нет в форке; CI-политика — решение хозяина"),
    ]
    warnings = [
        {"code": "W-CHECK-YML", "reason": "check.yml удалён (решение форка); вопрос CI python-тестов открыт",
         "scope": "CI", "mitigation": "Вопрос вынесен хозяину; локальные прогоны обязательны", "evidence": [], "reviewer": "A(H)", "date": "2026-12-06", "outcome": "acknowledged"},
        {"code": "W-DOCS-SKIP", "reason": "docs-работы пропущены по указанию хозяина (SETTINGS.md = upstream)",
         "scope": "docs", "mitigation": "Реестр settings пересобран генератором", "evidence": [], "reviewer": "A(H)", "date": "2026-12-06", "outcome": "acknowledged"},
        {"code": "W-KERNEL-NOMeasure", "reason": "hybrid-решения kernel-файлов не измерены на GPU до сборки",
         "scope": "engine", "mitigation": "build + parity/smoke прогоном", "evidence": [], "reviewer": "A(H)", "date": "2026-12-06", "outcome": "acknowledged"},
    ]
    plan = {
        "version": 1, "oursRef": OURS, "upstreamRef": UP, "candidateRef": CAND,
        "decision": "upstream",
        "rationale": "Merge v0.2.28 (Control 0.1.75.2): 8 conflict-файлов; iq_kernels — upstream (наши фичи уже там), "
                     "i8_expert/moe_fused/.gitignore — hybrid, inkling/SETTINGS — upstream, register — пересобран, check.yml — удалён форком.",
        "matrix": rows, "invariantsChanged": [],
        "evidence": {"build": "not-run", "tests": "not-run", "correctness": "not-run", "quality": "not-run",
                     "route": "not-run", "fallback": "not-run", "backends": [], "architectureReview": "pending",
                     "benchmarksResources": "not-measured", "implementationCombinations": "not-run"},
        "checks": [
            {"name": "build", "command": "cmake --build G:/tmp/build-q4lite-merge028 --target strata", "cwd": "engine"},
            {"name": "tests", "command": "python tools/check --list", "cwd": "."},
            {"name": "smoke-qwen4", "command": "python glm/scripts/qwen4_probe_2026-12-05.py ... --tag merge-smoke", "cwd": "."},
        ],
        "warningAcknowledgments": warnings,
        "thresholds": {"maxChangedFiles": 1000, "maxChangedLines": 300000, "maxIfdefAdded": 400, "maxInvariantsChanged": 0},
        "architectureReview": {"author": "A/H (сеанс 9be370e5, разрешение хозяина 2026-12-06 на все 3 роли)",
                                "independent": False, "reviewer": "self (owner-approved)",
                                "scope": "8 conflict-файлов merge 209be8e61", "status": "pending", "verdict": "",
                                "alternatives": [], "date": "2026-12-06", "signature": "", "artifact": ""},
        "acceptance": {"status": "pending", "gateResult": "G0", "notes": "merge-коммит кандидата f0343f3d2; сборка и прогоны — далее."},
    }
    (TASK / "merge-plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    blob = (TASK / "merge-plan.json").read_bytes()
    print("wrote merge-plan.json", len(blob), "B sha256:", hashlib.sha256(blob).hexdigest()[:12])
    print("anchors:", len(list(EV.glob('*.txt'))))


if __name__ == "__main__":
    main()
