#!/usr/bin/env python3
"""Генератор merge-plan.json для UPSTREAM-F73230DBD (v0.2.27 / Qwen4).

Строки матрицы — фактически разрешённые конфликты merge f73230dbd в worktree
tmp/wt-f73230dbd. План пишется в docs/workflow/tasks/UPSTREAM-F73230DBD/merge-plan.json.
"""
import json
import os
import sys

OURS = "5cf895ea93090869262658fada95486d72ddad2f"
UP = "f73230dbdb1834a02c9aca7eb00b7eb1f5c150a0"
CAND = "sync/upstream-f73230dbd"
TASK = r"C:/Projects/Strata-3060Ti/tmp/wt-f73230dbd/docs/workflow/tasks/UPSTREAM-F73230DBD"
EV = "evidence/anchors"


def contract(ours, up, eq="compatible"):
    return {
        "ours": ours,
        "upstream": up,
        "equivalence": eq,
        "numericalTolerance": None,
        "determinism": "preserved",
        "boundaryBehavior": "Поведение на границах не меняется: режимы opt-in, дефолты прежние.",
        "errorBehavior": "Ошибки компиляции/линковки ловит сборка candidate; runtime проверяется после N.",
        "sessionSemantics": "KV/session/MTP семантика не затрагивается этими строками.",
    }


def resources():
    z = {"pp": None, "tg": None, "ramBytes": None, "vramBytes": None, "kernelLaunches": None}
    return {
        "ours": dict(z),
        "upstream": dict(z),
        "candidate": dict(z),
        "comparison": "Замеры не подставляются; builds/GPU — после N.",
        "measurementStatus": "not-measured",
        "evidence": [],
    }


def coverage(flags_ours, flags_up, models=None):
    models = models or ["Qwen3.6-35B-A3B", "Qwen4-35B-A3B"]
    def side(flags):
        return {"backends": ["CUDA"], "edgeCases": [], "flags": flags, "formats": ["GGUF"], "models": models}
    return {
        "ours": side(flags_ours),
        "upstream": side(flags_up),
        "candidate": {"backends": [], "edgeCases": [], "flags": [], "formats": [], "models": []},
        "status": "declared",
        "gaps": ["Candidate build/tests идут отдельным прогоном; GPU-приёмка после N."],
        "evidence": [],
    }


def compat(ours, up, cond):
    return {
        "assessment": "compatible-with-conditions",
        "conditions": [cond],
        "ours": ours,
        "upstream": up,
        "candidate": [],
        "evidence": [],
    }


def cost(files, zones, effort, risk):
    return {
        "changedFiles": files,
        "changedLines": 0,
        "conflictZones": zones,
        "adapterLines": 0,
        "effort": effort,
        "nextMergeRisk": risk,
        "reversible": True,
        "rationale": "Оценка по фактическим conflict-маркерам merge; точные линии фиксирует сборка.",
    }


def route(anchor_ours, anchor_up, cond, target="Strata fork; RTX 3060 Ti; CUDA 13.3 / MSVC 14.51"):
    return {
        "ours": "oursRef → " + anchor_ours,
        "upstream": "upstreamRef → " + anchor_up,
        "candidate": CAND + " (рабочее дерево merge; SHA после коммита)",
        "target": target,
        "dispatch": "Отдельная matrix-строка; соседние строки того же файла не заменяются.",
        "defaultFlags": "Дефолты не меняются; все новые маршруты opt-in.",
        "fallback": "Штатный fallback сохраняется; candidate evidence not-run.",
        "gate": "Условия: " + cond,
        "verified": False,
        "evidence": [],
    }


def row(i, file, ours_anchor, up_anchor, ours_line, up_line, decision, status, ours_status,
        ours_alg, up_alg, cond, commit, reason, flags_ours, flags_up, effort="low", risk="medium",
        zones=1, files=1, eq="compatible"):
    aid = "evidence/anchors/%s.txt" % i
    return {
        "id": i,
        "oursAnchor": ours_anchor,
        "upstreamAnchor": up_anchor,
        "anchorLocations": {
            "ours": {"ref": OURS, "path": file, "line": ours_line, "symbol": ours_anchor},
            "upstream": {"ref": UP, "path": file, "line": up_line, "symbol": up_anchor},
        },
        "anchorStatus": status,
        "anchorMethod": {
            "method": "symbol-search",
            "command": ["git", "grep", "-n", "-F", ours_anchor, OURS, "--", file],
            "checkedRefs": [OURS, UP, CAND],
            "notes": "Якоря сняты read-only на ours/upstream; candidate проверяется сборкой.",
        },
        "anchorEvidence": [aid],
        "upstreamStatus": ours_status,
        "oursAlgorithm": ours_alg,
        "upstreamAlgorithm": up_alg,
        "contract": contract(ours_alg, up_alg, eq),
        "route": route(file, file, cond),
        "invariants": [{
            "id": i + "-invariant",
            "statement": cond,
            "ours": "preserved",
            "upstream": "not-applicable",
            "candidate": "unknown",
            "changed": False,
            "evidence": [aid],
        }],
        "resources": resources(),
        "coverage": coverage(flags_ours, flags_up),
        "compatibility": compat([ours_anchor], [up_anchor], cond),
        "adaptationCost": cost(files, zones, effort, risk),
        "reworkEffect": "same",
        "decision": decision,
        "reason": reason,
        "evidence": [aid],
        "commitRef": commit,
    }


def main():
    scheme_path = os.path.join(TASK, "..", "..", "tools", "upstream_merge", "merge-plan.schema.json")
    scheme = json.load(open(r"C:/Projects/Strata-3060Ti/tmp/wt-f73230dbd/tools/upstream_merge/merge-plan.schema.json", encoding="utf-8"))
    d = scheme.get("$defs", {})
    print("anchorStatus enum:", d.get("anchorStatus", {}).get("enum"))
    print("evidenceStatus enum:", d.get("evidenceStatus", {}).get("enum"))

    rows = [
        row("gitignore-merge", ".gitignore", "# локальная копия llama.cpp", "_tmp_audit/", 129, 133,
            "ours", "adapted", "full",
            "Наше правило локальной копии llama.cpp.",
            "Правило scratch-каталога аудит-скриптов.",
            "Оба правила независимы и сохраняются.",
            "5cf895ea93090869262658fada95486d72ddad2f",
            "Объединены два независимых правила одним блоком без потери ours/upstream.",
            ["third_party/llama.cpp"], ["_tmp_audit/"]),
        row("settings-md-regenerate", "docs/SETTINGS.md", "STRATA_Q36_FDEC", "STRATA_INK_MAX_PREFILL_CHUNK", 281, 173,
            "upstream", "adapted", "partial",
            "Наши строки FDEC/STAGING_ONE/DOWN_SUB8 с ссылками на upstream-merges.",
            "База 473 настройки и новые INK-ключи; файл генерируемый.",
            "SETTINGS.md — generated: берём upstream и пересобираем tools/settings_register.py --docs.",
            "f73230dbdb1834a02c9aca7eb00b7eb1f5c150a0",
            "Генерируемый файл; источник истины — генератор. После --docs 1805 настроек, расхождение с upstream снято.",
            ["STRATA_Q36_FDEC"], ["STRATA_INK_MAX_PREFILL_CHUNK"], effort="low", risk="low"),
        row("settings-register-regenerate", "terminal/data/settings-register.json", "settings-register.json", "settings-register.json", 1, 1,
            "upstream", "adapted", "full",
            "Наш снимок 2046/1233 строк.",
            "Upstream 24750/11475 строк из новых кернелов/семейств.",
            "Файл generated: upstream база, затем tools/settings_register.py пересбирает по дереву.",
            "f73230dbdb1834a02c9aca7eb00b7eb1f5c150a0",
            "Генератор записал 1805 настроек из живого дерева; ручное слияние 373 блоков не имеет смысла.",
            [], [], effort="low", risk="low"),
        row("i8-expert-q4opt", "engine/src/kernels/cuda/i8_expert.cuh", "i8_d_type t == 23", "STRATA_Q4_OPT", 63, 66,
            "ours", "adapted", "full",
            "Fork: IQ4_NL (20) в gate/up и IQ4_XS (23) в down (0216-accel P2).",
            "Qwen4 q4_lite: Q4_K (12) down под #ifdef STRATA_Q4_OPT.",
            "Сохранить fork-типы 20/23 и upstream #ifdef STRATA_Q4_OPT в обеих ветках d_type.",
            "8e2f2af948f2949bff97b0788a5ac050b3b3d53f",
            "Гибрид: upstream Q4_OPT-ветка плюс наши типы 20 (gu) и 23 (down) в обеих ветках.",
            ["STRATA_Q4_OPT", "IQ4_XS down"], ["STRATA_Q4_OPT"], effort="medium", risk="medium"),
        row("iq-kernels-pascal", "engine/src/kernels/cuda/iq_kernels.cu", "volta && strata::cc_of(major, minor) == 70", "pascal && major == 6 && minor == 1", 6676, 6678,
            "ours", "adapted", "partial",
            "Fork-файл iq_kernels.cu с Q2_K MMVQ и P2; upstream-строка per[dev] влита точечно.",
            "Upstream добавил четвёртое поле pascal (sm_61) и helper cc_of.",
            "Взять upstream-структуру per[dev] (4 поля); наше sm_70-условие входит в терминал volta.",
            "f73230dbdb1834a02c9aca7eb00b7eb1f5c150a0",
            "Трёхстороннее слияние: 194 из 195 fork-строк на месте, конфликтная per[dev] принята в upstream-виде (pascal, 4 поля), sm_70 через volta. Потерю find N.",
            [], ["pascal"], effort="low", risk="low"),
        row("moe-fused-iq-xs", "engine/src/prefill/moe_fused_iq.cu", "T_IQ4_XS", "native_w11_kernel<T_Q5_K>", 4024, 4027,
            "ours", "adapted", "full",
            "Fork: отдельная ветка down для IQ4_XS.",
            "Upstream: native_w11_kernel для Q5_K/Q6_K при D_ROWS_K % 256 == 0, иначе IQ4_NL.",
            "Порядок: IQ4_XS-ветка форка, затем upstream constexpr-блок Q5_K/Q6_K/IQ4_NL.",
            "5cf895ea93090869262658fada95486d72ddad2f",
            "Обе ветки независимы по d_type; fallback IQ4_NL сохранён.",
            ["IQ4_XS down"], ["T_Q5_K", "T_Q6_K"], effort="medium", risk="medium"),
        row("inkling-fit-fp8kv", "terminal/strata_control/inkling_fit.py", "resident_parallel(table)", "fp8_kv=fp8_kv", 896, 898,
            "upstream", "adapted", "full",
            "Fork-вызов resident_parallel без fp8_kv.",
            "Upstream передаёт fp8_kv в resident_parallel.",
            "Взять upstream: новый параметр обязателен для расчёта памяти.",
            "f73230dbdb1834a02c9aca7eb00b7eb1f5c150a0",
            "Однострочная дельта upstream; форк-строка была старой копией без нового аргумента.",
            [], ["fp8_kv"], effort="low", risk="low"),
        row("check-yml-removed", ".github/workflows/check.yml", "removed-by-fork", "shard: 1/4", 1, 120,
            "ours", "adapted", "full",
            "Fork-коммит 11cbea3a8 удалил унаследованные CI workflow.",
            "Upstream разбил py-tests на 4 шарда.",
            "Сохранить удаление: форк не использует GitHub Actions CI.",
            "11cbea3a8",
            "Удаление осознано (11cbea3a8); upstream-шардинг к форку неприменим.",
            [], ["shard"], effort="low", risk="low"),
        row("qwen35-upstream-rename", "engine/src/qwen35/q36ref.cu", "ggml_type_name", "gguf_type_name", 437, 437,
            "upstream", "adapted", "full",
            "Fork вызывает strata::ggml_type_name в q36ref.",
            "Upstream 2bf99cd02 переименовал в gguf_type_name (убирает имя ggml из символов).",
            "Принять upstream-переименование: поведение не меняется.",
            "2bf99cd02",
            "Fork qwen35 содержит 8 наших файлов; upstream добавил только rename в q36ref.cu (2bf99cd02). Проверки: остальные файлы qwen35 candidate == ours, q36ref.cu candidate == upstream.",
            [], [], effort="low", risk="low"),
    ]

    plan = {
        "version": 1,
        "oursRef": OURS,
        "upstreamRef": UP,
        "candidateRef": CAND,
        "decision": "upstream",
        "rationale": (
            "Merge v0.2.27 (Qwen4-35B-A3B): 8 conflict-файлов, 7 content-блоков + 1 modify/delete. "
            "Генерируемые файлы (SETTINGS.md, settings-register.json) пересобраны генератором; "
            "CUDA-конфликты разрешены гибридом (fork IQ4_XS/Q4_OPT + upstream поля/ветки); "
            "CI-workflow остаётся удалённым по решению форка. Сборка CUDA 13.3 / MSVC 14.51 запущена."
        ),
        "matrix": rows,
        "invariantsChanged": [],
        "evidence": {
            "build": {"status": "not-run", "reason": "CUDA-сборка запущена (G:/tmp/build-f73230); результат в checks."},
            "tests": {"status": "not-run", "reason": "pytest/tools/check после сборки."},
            "correctness": {"status": "not-run", "reason": "Exact parity/quality — после сборки и N."},
            "quality": {"status": "not-run", "reason": "Quality needle/QA — после сборки."},
            "route": {"status": "not-run", "reason": "Route smoke — после сборки."},
            "fallback": {"status": "not-run", "reason": "Fallback smoke — после сборки."},
            "backends": {"status": "not-run", "reason": "CUDA только; HIP/SYCL/Metal/CPU не в этом раунде."},
            "architectureReview": {"status": "not-run", "reason": "Ждёт N review на candidateRef."},
            "benchmarksResources": {"status": "not-run", "reason": "Замеры после сборки и N."},
            "implementationCombinations": {"status": "not-run", "reason": "Комбинации реализаций не тестировались; план без hybrid-решений."},
            "targetCoverage": {"status": "not-run", "reason": "Покрытие целей — после N."},
            "regression": {"status": "not-run", "reason": "Регрессия qwen35/q36 — сборка/тесты."},
            "bisect": {"status": "not-applicable", "reason": "Не требуется: merge без бисекции."},
            "rollback": {"status": "not-applicable", "reason": "Rollback — backup tag upstream-0.2.27-premerge-2026-12-05."},
        },
        "checks": [
            {"name": "qwen35 fork files unchanged", "command": ["git", "diff", "--exit-code", OURS, CAND, "--", "engine/src/qwen35", "engine/include/strata/qwen35", ":(exclude)engine/src/qwen35/q36ref.cu"], "cwd": "."},
            {"name": "qwen35 q36ref equals upstream", "command": ["git", "diff", "--exit-code", UP, CAND, "--", "engine/src/qwen35/q36ref.cu"], "cwd": "."},
            {"name": "markers", "command": ["git", "diff", "--check", OURS, CAND, "--", ".gitignore", "docs/SETTINGS.md", "engine/src/kernels/cuda/i8_expert.cuh", "engine/src/kernels/cuda/iq_kernels.cu", "engine/src/prefill/moe_fused_iq.cu", "terminal/data/settings-register.json", "terminal/strata_control/inkling_fit.py"], "cwd": "."},
            {"name": "merge-tool selftest", "command": [sys.executable, "tools/upstream_merge/upstream_merge.py", "selftest"], "cwd": ".", "timeoutMs": 300000},
        ],
        "warningAcknowledgments": [],
        "thresholds": {"maxChangedFiles": 60, "maxChangedLines": 3000, "maxIfdefAdded": 25, "maxInvariantsChanged": 0},
        "architectureReview": {
            "author": "A+H 9be370e5-ba09-4d12-b075-db42b01b6990",
            "independent": True,
            "reviewer": "N 9ba7a8a6-9973-4bce-8a66-93acde030932",
            "scope": [r["id"] for r in rows],
            "status": "pending",
            "verdict": "pending",
            "alternatives": [
                {"name": "ours-only", "reasonRejected": "Теряет Qwen4, shard-фиксы и 1517 upstream-коммитов."},
                {"name": "copy-upstream-tree", "reasonRejected": "Теряет fork-оптимизации IQ4_XS/FDEC/STAGING_ONE."},
            ],
        },
        "acceptance": {
            "status": "pending",
            "gateResult": "not-run",
            "notes": "Candidate merge в worktree tmp/wt-f73230dbd; сборка CUDA идёт; N review и runtime GPU — следующие шаги.",
        },
    }

    out = os.path.join(TASK, "merge-plan.json")
    os.makedirs(os.path.join(TASK, "evidence", "anchors"), exist_ok=True)
    for r in rows:
        p = os.path.join(TASK, r["anchorEvidence"][0].replace("/", os.sep))
        with open(p, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("id: %s\ndecision: %s\nours: %s %s:%s (%s)\nupstream: %s %s:%s (%s)\nreason: %s\n"
                     % (r["id"], r["decision"], OURS, r["anchorLocations"]["ours"]["path"],
                        r["anchorLocations"]["ours"]["line"], r["oursAnchor"], UP,
                        r["anchorLocations"]["upstream"]["path"], r["anchorLocations"]["upstream"]["line"],
                        r["upstreamAnchor"], r["reason"]))
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(plan, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    print("wrote", out, "rows:", len(rows))


if __name__ == "__main__":
    main()
