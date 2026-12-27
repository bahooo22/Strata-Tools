#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build merge-plan.json + evidence files for the W18/W25 re-landing (sync/w18-w25-merge).

Writes into <wt>/docs/workflow/tasks/MERGE-W18W25-2026-12-26/:
  merge-plan.json, merge-report.ru.md, merge-report.en.md,
  evidence/anchors/<id>.txt, evidence/reports.md, evidence/rollback.md,
  architecture-review-request.md

Run from the sync worktree:  python -X utf8 build_merge_plan_w18w25.py <wt-path>
"""
import json
import pathlib
import subprocess
import sys

WT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else r"C:/Projects/Strata-3060Ti/tmp/wt-sync-w18w25")
TASK = "docs/workflow/tasks/MERGE-W18W25-2026-12-26"
EV = f"{TASK}/evidence"
OURS = "1ad0a16b6fd1a83d89b9f10e0d4bda4b3b82996e"
UPSTREAM = "b931c30634583e5db46bb8ef95433b13d588c249"   # synced upstream anchor v0.2.41
CANDIDATE = "merge-w18w25-candidate"                      # lightweight tag set on E1 after commit
REV = CANDIDATE
DATE = "2026-12-26"

W18 = "docs/workflow/tasks/W18-Q35ALLPORTS-2026-12-25"
W25 = "docs/workflow/tasks/W25-FEATUREMAP-2026-12-25"


def git(*args):
    return subprocess.run(["git", "-C", str(WT), *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace").stdout


def write(rel, text):
    p = WT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8", newline="\n")


# --- anchors evidence: one file per matrix row ---------------------------------------------
ANCHORS = {
    "P1-fdec-fp8": ("engine/src/qwen35/q36_fdec_decode.cuh", None, "fdec_fp8_pair"),
    "P2-fdec-cli": ("STRATA_Q36_FDEC", None, "cli_fdec"),
    "P3-algo-audit2": ("engine/src/qwen35/q36_engine.cu", None, "REBALANCE_PARTIAL"),
    "P4-pin-q36": ("engine/include/strata/core/pin_budget.hpp", "engine/include/strata/core/pin_budget.hpp", "pin_reserve_take"),
    "P6-resident-headroom": ("STRATA_RESIDENT_HEADROOM_GIB", None, "resident_headroom"),
    "P7-ledger-core": ("engine/src/qwen35/q36_engine.cu", None, "feature_ledger.hpp"),
    "P8-ledger-q36": ("engine/src/qwen35/q36_engine.cu", None, "q36.fa-check"),
    "P9-ledger-q4": ("engine/src/program/generate.cpp", None, "q4.l3-prefetch"),
    "P10-ledger-nemotron": ("engine/src/nemotron/gpu/init.cu", None, "nemo.staging-v2"),
    "P11-showcase": ("docs/TERMINAL.md", None, "docs/FEATURE-REGISTRY.json"),
    "P12-workflow": ("docs/workflow/state.json", None, "W25-FEATUREMAP-2026-12-25"),
}


def anchor_file(mid, ours_anchor, upstream_anchor, candidate_anchor):
    out = [f"# anchors {mid}", f"oursAnchor: {ours_anchor}"]
    for ref in (OURS, UPSTREAM, "HEAD"):
        r = subprocess.run(["git", "-C", str(WT), "grep", "-I", "-F", "-n", "-e", ours_anchor, ref, "--"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        out.append(f"--- git grep -F -n {ours_anchor!r} {ref} -- (rc={r.returncode})")
        out.append("\n".join(r.stdout.splitlines()[:12]) or "(no matches)")
    if upstream_anchor:
        r = subprocess.run(["git", "-C", str(WT), "ls-tree", "-r", "--name-only", UPSTREAM, "--", upstream_anchor],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        out.append(f"--- upstream path {upstream_anchor}: {r.stdout.strip() or '(absent)'}")
    if candidate_anchor:
        r = subprocess.run(["git", "-C", str(WT), "grep", "-I", "-F", "-n", "-e", candidate_anchor, "HEAD", "--"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        out.append(f"--- candidate symbol {candidate_anchor}: rc={r.returncode}")
        out.append("\n".join(r.stdout.splitlines()[:8]) or "(no matches)")
    write(f"{EV}/anchors/{mid}.txt", "\n".join(out) + "\n")
    return f"{EV}/anchors/{mid}.txt"


anchor_ev = {}
for mid, (oa, ua, ca) in ANCHORS.items():
    anchor_ev[mid] = anchor_file(mid, oa, ua, ca)

# --- generic builders -----------------------------------------------------------------------
def contract(ours, upstream, boundary, error, session, equivalence="unknown", determinism="preserved"):
    return {"ours": ours, "upstream": upstream, "equivalence": equivalence,
            "numericalTolerance": None, "determinism": determinism,
            "boundaryBehavior": boundary, "errorBehavior": error, "sessionSemantics": session}


def route(ours, upstream, candidate, gate, dispatch, fallback, default_flags, target, verified, evidence):
    return {"ours": ours, "upstream": upstream, "candidate": candidate, "gate": gate, "dispatch": dispatch,
            "fallback": fallback, "defaultFlags": default_flags, "target": target, "verified": verified,
            "evidence": evidence}


def inv(iid, statement, ours, upstream, candidate):
    return {"id": iid, "statement": statement, "ours": ours, "upstream": upstream, "candidate": candidate,
            "changed": False}


def cov(models, backends, formats, flags, edge):
    return {"models": models, "backends": backends, "formats": formats, "flags": flags, "edgeCases": edge}


def coverage(ours, upstream, candidate, gaps):
    return {"status": "declared", "ours": ours, "upstream": upstream, "candidate": candidate,
            "gaps": gaps, "evidence": [{"category": "targetCoverage"}]}


def compat(ours, upstream, candidate, conditions):
    return {"ours": ours, "upstream": upstream, "candidate": candidate, "assessment": "compatible",
            "conditions": conditions, "evidence": [{"category": "backends"}]}


def resources(status, ours, upstream, comparison, candidate=None):
    r = {"measurementStatus": status, "ours": ours, "upstream": upstream,
         "comparison": comparison, "evidence": [{"category": "benchmarksResources"}]}
    if candidate:
        r["candidate"] = candidate
    return r


def cost(files, lines, effort, reversible, risk, rationale, zones=0):
    return {"changedFiles": files, "changedLines": lines, "conflictZones": zones, "effort": effort,
            "reversible": reversible, "nextMergeRisk": risk, "rationale": rationale}


def item(mid, ours_anchor, upstream_anchor, upstream_status, anchor_status, candidate_anchor,
         ours_algorithm, upstream_algorithm, contract_obj, route_obj, invariants, resources_obj,
         coverage_obj, compat_obj, cost_obj, rework, reason, commit_ref, evidence_cats):
    refs = [{"category": c} for c in evidence_cats]
    return {
        "id": mid,
        "oursAnchor": ours_anchor,
        "upstreamAnchor": upstream_anchor,
        "anchorLocations": {"ours": {"ref": OURS, "path": "engine/src/qwen35/q36_engine.cu",
                                     "symbol": ours_anchor},
                            "upstream": ({"ref": UPSTREAM, "path": upstream_anchor} if upstream_anchor else None)},
        "anchorStatus": anchor_status,
        "anchorMethod": {"method": "symbol-search",
                         "command": ["git", "grep", "-I", "-F", "-n", ours_anchor, OURS, "--"],
                         "checkedRefs": [OURS, UPSTREAM, CANDIDATE],
                         "notes": "поиск якоря в ours, upstream-якоре и кандидате; вывод — в anchorEvidence"},
        "anchorEvidence": [anchor_ev[mid]],
        "upstreamStatus": upstream_status,
        "oursAlgorithm": ours_algorithm,
        "upstreamAlgorithm": upstream_algorithm,
        "contract": contract_obj,
        "route": route_obj,
        "invariants": invariants,
        "resources": resources_obj,
        "coverage": coverage_obj,
        "compatibility": compat_obj,
        "adaptationCost": cost_obj,
        "reworkEffect": rework,
        "decision": "ours",
        "reason": reason,
        "evidence": refs,
        "commitRef": commit_ref,
    }


HARDWARE = "RTX 3060 Ti 8 GiB, 32 GiB RAM, Windows x64"
SANE = "qwen35moe (KAT Coder qwen35moe) — W18; Qwen4-35B-A3B Abiray IQ4_XS — W25"

rows = []

rows.append(item(
    "P1-fdec-fp8", "engine/src/qwen35/q36_fdec_decode.cuh", None, "none", "preserved", None,
    "FDEC decode-attention для KV_FP8 (E4M3->half2, kFdecFp8Type=58); маршрут kv_type==KV_FP8 в fdec; "
    "O(ctx) на слой, тот же шаблон k_fdec_part<2,8,T>, что для Q8/Q4.",
    "В апстриме (b931c3063, v0.2.41) FDEC и KV_FP8 в q36 отсутствуют: q36_fdec_decode.cuh нет, STRATA_Q36_FDEC "
    "не находится; искать замену не у чего.",
    contract("fp8-значения KV декодируются E4M3->half2 в decode-attention; форматы Q8/Q4/FP8 дают идентичный "
             "логический результат на одних K/V", "в апстриме отсутствует",
             "T>4 или KV_F32 — прежний скалярный путь без fdec", "ошибок разбора нет: флаг opt-in",
             "сессии и KV-раскладка не меняются", "unknown"),
    route("q36 decode -> k_fdec_part<2,8,KV_FP8> (tensor cores)", "нет", "как ours; включается --fdec/STRATA_Q36_FDEC",
          "--fdec и KV_FP8", "один маршрут внутри q36", "--fdec не задан -> прежний скалярный путь",
          "--fdec opt-in (дефолт выкл)", "qwen35moe, CUDA sm_86", True, [{"category": "quality"}]),
    [inv("fdec-fp8-exact", "fp8-распаковка совпадает с оракулом e4m3_to_float", "preserved",
         "not-applicable", "preserved")],
    resources("measured", {"pp": None, "tg": None}, {"pp": None, "tg": None},
              "W18: 32k +7.4..12.3 % tg, 160k +22.1 % tg (fp8), 200k (q4_0 диагностика) +48.7 % tg; генерация "
              "бит-в-бит 680bed1b…", {"pp": None, "tg": None}),
    coverage(cov([], ["CUDA"], ["fp8", "q8_0", "q4_0"], ["--fdec"], ["T<=4"]),
             cov([], [], [], [], []),
             cov(["qwen35moe"], ["CUDA sm_86"], ["fp8", "q8_0", "q4_0"], ["--fdec"], ["T<=4", "ctx 160k", "ctx 200k"]),
             ["HIP/SYCL/Metal не собирались в этом ходе"]),
    compat(["CUDA-путь q36"], [], ["CUDA-путь q36 (файлы наши, апстрим их не содержит)"], []),
    cost(3, 207, "low", True, "low", "наши файлы q36_fdec_decode.cuh и q36_engine.cu; апстрим их не трогает"),
    "same",
    "наш патч; в апстриме отсутствует (full/partial нет) — оставляем ours", "d5d433b16",
    ["build", "tests", "correctness", "quality", "route"]))

rows.append(item(
    "P2-fdec-cli", "STRATA_Q36_FDEC", None, "none", "preserved", None,
    "мост --fdec -> E.cli_fdec: один bool в Engine, читается knob() в decode; до правки флаг разбирался и "
    "терялся (мёртвый флаг).",
    "В апстриме STRATA_Q36_FDEC и мост --fdec отсутствуют.",
    contract("--fdec вооружает FDEC-маршрут", "в апстриме отсутствует",
             "без --fdec поведение прежнее", "неизвестный флаг по-прежнему ошибка", "сессии не меняются",
             "unknown"),
    route("CLI -> Engine.cli_fdec -> knob() -> fdec-маршрут", "нет", "как ours", "--fdec",
          "один путь", "нет -> скалярный путь", "--fdec opt-in", "qwen35moe, CUDA sm_86", True,
          [{"category": "route"}]),
    [inv("fdec-flag-reaches-knob", "--fdec доходит до knob()", "preserved", "not-applicable", "preserved")],
    resources("measured", {"pp": None, "tg": None}, {"pp": None, "tg": None},
              "зонд 32k на exe W18: fdec_route=true при --fdec 1 (и на q4_0), иначе false", {"pp": None, "tg": None}),
    coverage(cov([], ["CUDA"], ["fp8", "q8_0", "q4_0"], ["--fdec"], []), cov([], [], [], [], []),
             cov(["qwen35moe"], ["CUDA sm_86"], ["fp8", "q8_0", "q4_0"], ["--fdec"], []),
             ["прочие backend не затронуты"]),
    compat(["CUDA-путь q36"], [], ["CUDA-путь q36"], []),
    cost(1, 3, "low", True, "low", "одна строка моста в q36_engine.cu"), "same",
    "наш патч; в апстриме отсутствует — ours", "89392aa2d", ["build", "tests", "route"]))

rows.append(item(
    "P3-algo-audit2", "engine/src/qwen35/q36_engine.cu", None, "none", "preserved", None,
    "пять находок второго аудита: static const bool вместо getenv на шаге, thread_local контейнеры вместо "
    "std::map, nth_element под STRATA_Q36_REBALANCE_PARTIAL (O(E) вместо O(E log E) на кэше), idx в sample, "
    "reserve в Serve.",
    "В апстриме этих правок нет: grep open_job/REBALANCE_PARTIAL/thread_local в q36_engine.cu пуст.",
    contract("поведение по умолчанию не меняется; частичная сортировка под флагом",
             "в апстриме отсутствует", "nth_element включается только под STRATA_Q36_REBALANCE_PARTIAL",
             "ошибок разбора нет", "сессии не меняются", "unknown"),
    route("q36 rebalance/sample/Serve", "нет", "как ours", "STRATA_Q36_REBALANCE_PARTIAL (opt-in)",
          "один путь", "флаг снят -> прежний sort", "дефолт не меняется", "qwen35moe, CUDA sm_86", True,
          [{"category": "benchmarksResources"}]),
    [inv("audit-default-identical", "дефолтные биты при снятом флаге идентичны", "preserved",
         "not-applicable", "preserved")],
    resources("measured", {"pp": None, "tg": None}, {"pp": None, "tg": None},
              "W18: rebalance 1.7-2.3x только пока массив в кэше (n<=1024); top-k в сэмплере снят (проигрывал 5.6x)",
              {"pp": None, "tg": None}),
    coverage(cov([], ["CUDA"], [], ["STRATA_Q36_REBALANCE_PARTIAL"], ["n<=1024"]), cov([], [], [], [], []),
             cov(["qwen35moe"], ["CUDA sm_86"], [], ["STRATA_Q36_REBALANCE_PARTIAL"], []),
             ["замеры только на одном exe/окне"]),
    compat(["CUDA-путь q36"], [], ["CUDA-путь q36"], []),
    cost(1, 47, "low", True, "low", "мелкие правки в q36_engine.cu, распределены по функциям"), "better",
    "наш патч; в апстриме отсутствует — ours", "7ff9d5780", ["tests", "benchmarksResources"]))

rows.append(item(
    "P4-pin-q36", "engine/include/strata/core/pin_budget.hpp", "engine/include/strata/core/pin_budget.hpp",
    "partial", "preserved", None,
    "подключение общего pin-бюджета в q36 place_experts: pin_reserve_take, host_alloc_guarded, "
    "pin_note_arena, pin_reserve_release_soft/hard, host_available_memory; отказ слоёв при нехватке RAM.",
    "Инфраструктура pin_budget.hpp и expert_source.hpp в апстриме полная и идентичная (git diff upstream -- "
    "pin_budget.hpp пуст), но подключения в q36_engine.cu нет (grep pin_reserve_take по upstream q36 пуст).",
    contract("резерв pinned-памяти берётся до арены и возвращается на READY; при нехватке — отказ слоя",
             "апстрим даёт те же функции, но q36 их не зовёт", "отказ слоя не роняет процесс",
             "host_alloc_guarded возвращает nullptr и код отказывает слой", "сессии не меняются", "compatible"),
    route("q36 place_experts -> pin_budget.hpp -> host_alloc_guarded", "нет подключения в q36",
          "как ours; инфраструктура апстримная, без копирования", "place_experts", "один путь",
          "нет резерва -> отказ слоя", "дефолт не меняется", "qwen35moe, CUDA sm_86", True,
          [{"category": "build"}]),
    [inv("pin-reserve-paired", "pin_reserve_take и pin_reserve_release_hard парны (READY)", "preserved",
         "preserved", "preserved")],
    resources("measured", {"pp": None, "tg": None}, {"pp": None, "tg": None},
              "W18: сборка sm_86 зелёная; прогоны 32k/160k/200k на exe W18 с pin-headroom", {"pp": None, "tg": None}),
    coverage(cov([], ["CUDA"], [], [], []), cov([], ["CUDA"], [], [], []),
             cov(["qwen35moe"], ["CUDA sm_86"], [], [], ["отказ слоя по RAM"]),
             ["отказ слоя по RAM не воспроизведён на этой машине"]),
    compat(["CUDA-путь q36"], ["pin_budget.hpp (идентичен)"], ["CUDA-путь q36 + общий pin_budget.hpp"], []),
    cost(4, 90, "low", True, "low", "инфраструктура не копируется — только подключение в нашем q36"), "same",
    "инфраструктура уже апстримная, наша часть — подключение в q36; решения upstream не добавляют — ours",
    "d53587c59", ["build", "tests", "correctness"]))

rows.append(item(
    "P6-resident-headroom", "STRATA_RESIDENT_HEADROOM_GIB", None, "none", "preserved", None,
    "STRATA_RESIDENT_HEADROOM_GIB доходит до обычной формы --resident-cpu-experts (generate.cpp): "
    "подбор o.resident_headroom из переменной; +2 строки справки usage().",
    "В апстриме переменная есть (ple_residency, generate.cpp), но 8 добавленных строк (usage и подбор для "
    "--resident-cpu-experts) отсутствуют: grep каждой строки по upstream пуст.",
    contract("переменная задаёт headroom для всех явных RAM-режимов", "апстрим даёт её только "
             "--resident-experts/--resident-budget-gib", "0 и отрицательные — прежнее поведение",
             "нет ошибок разбора", "сессии не меняются", "unknown"),
    route("generate.cpp main() -> o.resident_headroom", "частично", "как ours", "прямой текст",
          "один путь", "переменная не задана -> 8 GiB", "дефолт не меняется", "qwen4 (--resident-cpu-experts)",
          False, [{"category": "build"}]),
    [inv("resident-headroom-env", "env-переменная применяется к --resident-cpu-experts", "not-applicable",
         "not-applicable", "preserved")],
    resources("not-measured", {}, {}, "сборка sm_86 зелёная; живого прогона с переменной не было", {}),
    coverage(cov([], [], [], ["STRATA_RESIDENT_HEADROOM_GIB"], []), cov([], [], [], [], []),
             cov(["qwen4"], [], [], ["STRATA_RESIDENT_HEADROOM_GIB"], []),
             ["живой прогон с STRATA_RESIDENT_HEADROOM_GIB не снят; этап 3 плана"]),
    compat(["generate.cpp"], ["generate.cpp"], ["generate.cpp"], []),
    cost(1, 8, "low", True, "low", "8 строк в generate.cpp; регион не пересекается с апстримом"), "same",
    "наш патч (перенесён из рабочего дерева main); в апстриме отсутствует — ours", "ddb982f66",
    ["build", "tests"]))

rows.append(item(
    "P7-ledger-core", "engine/src/qwen35/q36_engine.cu", None, "none", "adapted", "feature_ledger.hpp",
    "новый модуль реестра: strata::core::feature(name, state, why), FeatureStatus{On,Off,Degraded}, "
    "feature_count/feature_line_at, print_feature_banner() (stderr, идемпотентно, под мьютексом); O(1) "
    "добавление и O(n) вывод на старте (n<=25).",
    "В апстриме feature_ledger.hpp/.cpp и feature() отсутствуют (grep по upstream пуст).",
    contract("реестр печатает on/off/degraded на старте", "в апстриме отсутствует",
             "вывод в stderr, stdout не трогается", "ошибок разбора нет", "сессии не меняются", "unknown"),
    route("startup -> feature() -> print_feature_banner()", "нет", "как ours", "всегда (баннер)",
          "один путь", "без вызовов баннер пуст", "дефолт не меняется", "q36, q4, nemotron", True,
          [{"category": "tests"}]),
    [inv("banner-idempotent", "print_feature_banner идемпотентен и не пишет в stdout", "not-applicable",
         "not-applicable", "preserved")],
    resources("not-measured", {}, {}, "перф не мерился: один блок печати при старте; тест feature_ledger_test PASS", {}),
    coverage(cov([], ["CPU"], [], [], ["race/повтор"]), cov([], [], [], [], []),
             cov([], ["CPU"], [], [], ["повторный вызов", "гонка"]),
             ["GPU-стенд не нужен: механизм host-only"]),
    compat(["новые файлы"], [], ["новые файлы (не конфликтует с апстримом)"], []),
    cost(4, 282, "low", True, "low", "новые файлы + 1 строка в cmake-списке исходников"), "same",
    "новая возможность (новая фича); в апстриме отсутствует — ours", "8cb9a5304",
    ["tests", "build"]))

rows.append(item(
    "P8-ledger-q36", "engine/src/qwen35/q36_engine.cu", None, "none", "adapted", "q36.fa-check",
    "12 записей q36.* (fdec-decode, kv-fp8, fa-variant, f16lo-residual-softmax, pinned-expert-host-memory, "
    "read-windows, super-chunk, gdn-checkpoints, batch-sessions, scorer-indexer, request-profile, fa-check) "
    "и print_feature_banner() перед READY; +64/-3 в q36_engine.cu.",
    "В апстриме q36.* записей и print_feature_banner нет.",
    contract("q36 печатает состояние своих гейтов", "в апстриме отсутствует", "stdout не меняется",
             "ошибок разбора нет", "сессии не меняются", "unknown"),
    route("run() перед READY -> feature(...) -> banner", "нет", "как ours; SPR-волна вынесет список в "
          "q36_feature_map.cuh", "всегда", "один путь", "—", "дефолт не меняется", "qwen35moe", True,
          [{"category": "tests"}, {"category": "route"}]),
    [inv("q36-banner-live", "живой баннер перечисляет q36.* на старте", "not-applicable", "not-applicable",
         "preserved")],
    resources("measured", {}, {}, "W25: паритет окон 160k/200k; 32k pass", {}),
    coverage(cov([], [], [], [], []), cov([], [], [], [], []),
             cov(["qwen35moe"], ["CUDA sm_86"], [], ["q36.*"], []), []),
    compat(["q36_engine.cu"], ["q36_engine.cu"], ["q36_engine.cu"], []),
    cost(1, 64, "low", True, "medium", "вставки в апстримный q36_engine.cu; SPR-волна сократит их до вызова "
         "q36_report_features() + include"), "same",
    "новая возможность; в апстриме отсутствует — ours", "8cb9a5304", ["tests", "route", "benchmarksResources"]))

rows.append(item(
    "P9-ledger-q4", "engine/src/program/generate.cpp", None, "none", "adapted", "q4.l3-prefetch",
    "5 записей q4.* (l3-prefetch, layer-graphs, cpu-expert-pool, native-expert-pack, gpu-stage-split) и "
    "print_feature_banner() в generate.cpp; +22 строки.",
    "В апстриме q4.* записей и print_feature_banner нет.",
    contract("q4 печатает состояние гейтов", "в апстриме отсутствует", "stdout не меняется",
             "ошибок разбора нет", "сессии не меняются", "unknown"),
    route("generate main() -> feature(...) -> banner", "нет", "как ours; SPR-волна вынесет список в "
          "q4_feature_map.hpp", "всегда", "один путь", "—", "дефолт не меняется", "qwen4", True,
          [{"category": "route"}]),
    [inv("q4-banner-live", "q4_lite-сборка подтверждает пять q4.* баннером", "not-applicable", "not-applicable",
         "preserved")],
    resources("measured", {}, {}, "W25: q4_lite-баннер подтвердил пять q4.*; 32k pass", {}),
    coverage(cov([], [], [], [], []), cov([], [], [], [], []),
             cov(["qwen4"], ["CUDA sm_86 (q4_lite-сборка)"], [], ["q4.*"], []), []),
    compat(["generate.cpp"], ["generate.cpp"], ["generate.cpp"], []),
    cost(1, 22, "low", True, "low", "вставки в апстримный generate.cpp; SPR-волна сократит их до вызова "
         "q4_report_features() + include"), "same",
    "новая возможность; в апстриме отсутствует — ours", "8cb9a5304", ["route", "tests"]))

rows.append(item(
    "P10-ledger-nemotron", "engine/src/nemotron/gpu/init.cu", None, "none", "adapted", "nemo.staging-v2",
    "8 записей nemo.* (staging-v2, pinned-expert-cache, kv-mix, async-routing, expert-prefetch, band-prefill, "
    "sparse-prefill, chat-reuse-v2), print_feature_banner в http/serve, выделенный стенд strata-nemotron.exe "
    "(exe_main.cpp + cmake).",
    "Каталога engine/src/nemotron в апстриме нет (каталог форковый), сравнивать не с чем — фича наша целиком.",
    contract("nemotron печатает состояние гейтов", "в апстриме отсутствует", "stdout не меняется",
             "ошибок разбора нет", "сессии не меняются", "unknown"),
    route("nemotron init -> feature(...) -> banner", "нет", "как ours; SPR-волна вынесет список в "
          "feature_map.cuh", "всегда", "один путь", "—", "дефолт не меняется", "nemotron", True,
          [{"category": "tests"}]),
    [inv("nemo-banner-live", "strata-nemotron.exe печатает баннер", "not-applicable", "not-applicable",
         "preserved")],
    resources("measured", {}, {}, "W25: срез 160k на кандидате pp 947.5, tg 25.0 (без baseline: база main "
              "без nemotron-цели); сборка sm_86 зелёная", {}),
    coverage(cov([], [], [], [], []), cov([], [], [], [], []),
             cov(["nemotron ThinkingCap"], ["CUDA sm_86"], [], ["nemo.*"], []),
             ["прогон baseline не строится: main-база собрана без nemotron-цели"]),
    compat(["nemotron (форковый каталог)"], [], ["nemotron (форковый каталог)"], []),
    cost(7, 80, "low", True, "low", "форковые файлы; SPR-волна сократит записи до вызова feature_map"), "same",
    "новая возможность; в апстриме каталога нет — ours", "f6763b263", ["build", "tests"]))

rows.append(item(
    "P11-showcase", "docs/TERMINAL.md", None, "none", "adapted", "docs/FEATURE-REGISTRY.json",
    "витрины реестра: FEATURE-REGISTRY.json (663), feature-registry-board.html (910), FEATURE-MAP.auto.md "
    "(127), FEATURE-MAP.md (125), FEATURE-REGISTRY.md (52), TERMINAL.md (1).",
    "В апстриме файлов FEATURE-* и строки Feature ledger в TERMINAL.md нет.",
    contract("документация соответствует коду реестра", "в апстриме отсутствует", "—",
             "—", "—", "unknown"),
    route("docs -> README/борд", "нет", "как ours", "—", "один путь", "—", "—", "документация", True,
          [{"category": "tests"}]),
    [inv("showcase-synced", "снимок реестра сверен с кодом (610 проверок без находок)", "not-applicable",
         "not-applicable", "preserved")],
    resources("not-measured", {}, {}, "перф не применим: документация", {}),
    coverage(cov([], [], [], [], []), cov([], [], [], [], []),
             cov([], [], ["json", "md", "html"], [], []), []),
    compat(["docs/TERMINAL.md"], ["docs/TERMINAL.md"], ["docs/TERMINAL.md"], []),
    cost(6, 1878, "low", True, "low", "доки и борд; пересечение с апстримом только TERMINAL.md (+1 строка)"),
    "same", "новая витрина; в апстриме отсутствует — ours", "6fe9d637b", ["tests"]))

rows.append(item(
    "P12-workflow", "docs/workflow/state.json", None, "none", "adapted", "W25-FEATUREMAP-2026-12-25",
    "артефакты workflow v3 задач W18 и W25 (TASK_IDEA..UPSTREAM_PR_CHECK, PATCH.diff, metrics.json), "
    "union state.json (tasks=75) и events.jsonl (1237).",
    "Контур docs/workflow — форковый; в апстриме отсутствует.",
    contract("журнал задач workflow v3", "в апстриме отсутствует", "—", "—", "—", "unknown"),
    route("workflow.py", "нет", "как ours; union при слиянии скриптом wf_stage_union.py", "—", "один путь",
          "—", "—", "workflow", True, [{"category": "tests"}]),
    [inv("state-union", "union state.json не теряет записи обеих задач; tasks=75", "not-applicable",
         "not-applicable", "preserved")],
    resources("not-measured", {}, {}, "перф не применим", {}),
    coverage(cov([], [], [], [], []), cov([], [], [], [], []),
             cov([], [], ["json", "jsonl", "md", "diff", "mmd"], [], []), []),
    compat(["docs/workflow"], [], ["docs/workflow"], []),
    cost(34, 2317, "low", True, "low", "форковые артефакты; при слиянии — union"), "same",
    "форковый контур; в апстриме отсутствует — ours", "026bf6ab0", ["tests"]))

# --- root plan ------------------------------------------------------------------------------
EVIDENCE = {
    "build": {
        "status": "passed", "revision": REV,
        "artifacts": [f"{EV}/build-logs/configure.txt", f"{EV}/build-logs/build-86.txt", f"{EV}/build-logs/build-first-arch120.txt"],
        "details": "F:/tmp/build-main-1225: configure RC=0; сборка целей strata-q36.exe strata-nemotron.exe "
                   "feature_ledger_test fdec_decode_golden с CMAKE_CUDA_ARCHITECTURES=86: BUILD_RC=0 (201/201). "
                   "Первая сборка с дефолтным arch=120 собралась, но ядра не запускаются на sm_86 — пересобрано "
                   "с 86."},
    "tests": {
        "status": "passed", "revision": REV,
        "artifacts": [f"{EV}/test-logs/feature_ledger_test.txt", f"{EV}/test-logs/fdec_decode_golden.txt"],
        "details": "feature_ledger_test: PASS (banner records=260 printed=1 again=1); "
                   "fdec_decode_golden: 16384 checks, 0 failed (sm_86)."},
    "correctness": {
        "status": "passed", "revision": REV,
        "artifacts": [f"{W18}/FULL_RUN_REPORT.md", f"{W25}/FULL_RUN_REPORT.md"],
        "details": "Генерация бит-в-бит: W18 160k/200k sha 680bed1b736f3ebb4d80b13f9ec2b48817be0b4479a4a3319511e113b310ef14; "
                   "W25 160k/200k те же sha; 32k паритет; golden fp8-оракул."},
    "quality": {
        "status": "passed", "revision": REV,
        "artifacts": [f"{W18}/REVIEW_REPORT.md", f"{W25}/REVIEW_REPORT.md", f"{EV}/test-logs/fdec_decode_golden.txt"],
        "details": "CODE_APPROVED обеих задач (C1..C10), golden-фикстура E4M3, численная семантика дефолта не "
                   "меняется (new features opt-in)."},
    "route": {
        "status": "passed", "revision": REV,
        "artifacts": [f"{W18}/UPSTREAM_PR_CHECK.md", f"{W25}/UPSTREAM_PR_CHECK.md"],
        "details": "Маршруты: --fdec включает FDEC (fdec_route=true, зонд 32k); --kv fp8/q4_0 маршруты; "
                   "feature-баннер печатается на старте."},
    "fallback": {
        "status": "passed", "revision": REV,
        "artifacts": [f"{W25}/FAST_RUN_REPORT.md", f"{W18}/FAST_RUN_REPORT.md"],
        "details": "Дефолт без флагов не изменён: --fdec не задан -> скалярный путь; без ledger-вызова баннер пуст; "
                   "fp8 KV только по --kv."},
    "backends": {
        "status": "passed", "revision": REV,
        "artifacts": [f"{EV}/build-logs/build-86.txt"],
        "details": "CUDA sm_86 собрана и проверена. HIP/SYCL/Metal в этом ходе не собирались: правки лежат в "
                   "CUDA-путях qwen35/nemotron/program и общих cmake-целях CUDA-сборки."},
    "architectureReview": {
        "status": "not-run", "revision": REV,
        "reason": "подпись независимого ревьюера ожидается (architecture-review-request.md подготовлен)",
        "details": "Запрошена подпись у хозяйки/выделенного N-сеанса; до неё гейт вернёт "
                   "architecture-review-incomplete и reviewer-not-independent."},
    "benchmarksResources": {
        "status": "passed", "revision": REV,
        "baseline": {"label": "1ad0a16b6 (main до переноса)", "revision": OURS,
                     "artifact": f"{W18}/FULL_RUN_REPORT.md"},
        "experimentProfile": {"id": "w18-w25-full-windows", "model": SANE, "hardware": HARDWARE,
                              "backend": "CUDA", "format": "GGUF", "quantization": "IQ4_XS",
                              "contextTokens": 200000, "flags": {"max_new": 64}},
        "repeats": 2,
        "results": [
            {"name": "W18 160k tg (fp8, fdec)", "value": 16.0, "baselineValue": 13.1, "unit": "tok/s",
             "delta": 22.1, "passed": True, "artifact": f"{W18}/FULL_RUN_REPORT.md"},
            {"name": "W18 200k tg (q4_0, fdec, диагностика)", "value": 17.7, "baselineValue": 11.9,
             "unit": "tok/s", "delta": 48.7, "passed": True, "artifact": f"{W18}/FULL_RUN_REPORT.md"},
            {"name": "W25 160k pp (кандидат vs база)", "value": 819.5, "baselineValue": 821.4, "unit": "tok/s",
             "delta": -0.24, "passed": True, "artifact": f"{W25}/FULL_RUN_REPORT.md"},
            {"name": "W25 200k pp (кандидат vs база)", "value": 602.0, "baselineValue": 598.1, "unit": "tok/s",
             "delta": 0.65, "passed": True, "artifact": f"{W25}/FULL_RUN_REPORT.md"},
        ],
        "tolerances": [], "artifact": f"{EV}/reports.md",
        "details": "Замеры W18/W25 (25.12, тихие повторы); 200k fp8 на 8 GiB не стартует — снимает W26."},
    "implementationCombinations": {
        "status": "passed", "revision": REV,
        "artifact": f"{EV}/reports.md", "combinations": [{"implementation": "ours-only", "revision": REV, "status": "passed",
                          "evidence": [{"category": "tests"}, {"category": "correctness"}]}],
        "details": "Все решения matrix — ours; комбинации upstream-only/hybrid не применяются (в апстриме "
                   "наших фич нет)."},
    "targetCoverage": {
        "status": "passed", "revision": REV,
        "targets": {"models": ["qwen35moe (KAT)", "qwen4 (Abiray IQ4)", "nemotron ThinkingCap"],
                    "backends": ["CUDA sm_86"], "formats": ["GGUF"],
                    "flags": ["--fdec", "--kv fp8", "--kv q4_0", "--resident-cpu-experts"], "edgeCases": ["ctx 160k", "ctx 200k"]},
        "gaps": ["HIP/SYCL/Metal не собирались в этом ходе", "живой прогон STRATA_RESIDENT_HEADROOM_GIB не снят"], "artifact": f"{EV}/reports.md",
        "details": "Покрытие по артефактам W18/W25 и сборке/тестам sm_86."},
    "regression": {
        "status": "passed", "revision": REV,
        "artifacts": [f"{W18}/FULL_RUN_REPORT.md", f"{W25}/FULL_RUN_REPORT.md", f"{EV}/test-logs/feature_ledger_test.txt"],
        "details": "Дефолт без флагов не меняется; 32k паритет; 160k/200k W25 паритет."},
    "bisect": {
        "status": "not-applicable", "revision": REV,
        "reason": "регрессии не обнаружено — бисект не требуется",
        "details": "все решения ours, дельта изолирована флагами", "manualVerdict": "accepted",
        "reviewer": "self (owner-approved)", "date": DATE},
    "rollback": {
        "status": "passed", "revision": REV,
        "artifacts": [f"{EV}/rollback.md"],
        "details": "revert merge-коммитов sync-ветки и cherry-pick resident; каждая фича opt-in."},
}

plan = {
    "version": 1,
    "author": "self (owner-approved, A+H+N в одном сеансе)",
    "oursRef": OURS,
    "upstreamRef": UPSTREAM,
    "candidateRef": CANDIDATE,
    "decision": "ours",
    "rationale": (
        "Переписывание переноса W18/W25 в main по правилам merge-with-evidence вместо squash-коммитов. "
        "upstreamRef — синкнутый якорь апстрима v0.2.41 (b931c3063, merge-base main<->upstream/main на 25.12): "
        "дерево кандидата обязано содержать этот якорь, а следующий мерж с обновлениями апстрима (90 коммитов "
        "после b931c3063) — отдельная задача этапа 4 плана. Все 11 патчей (P1–P4, P6–P12) W18/W25 перечислены в matrix и "
        "решаются как ours: в апстриме на b931c3063 ни FDEC, ни ledger, ни resident-headroom не существуют "
        "(P4 — partial: инфраструктура pin_budget в апстриме полная, подключения в q36 нет). HISTORY: "
        "sync/w18-w25-merge = merge --no-ff task/W18 + cherry-pick resident + merge --no-ff task/W25; дерево "
        "совпадает с прежним squash f9a86ebf1 до байта, дальше — пост-мерж SPR-волна."
    ),
    "matrix": rows,
    "invariantsChanged": [],
    "evidence": EVIDENCE,
    "checks": [],
    "warningAcknowledgments": [],
    "thresholds": {"maxFileLines": 600, "minOurRegionLines": 100},
    "architectureReview": {
        "status": "pending",
        "scope": [r["id"] for r in rows],
        "author": "self (owner-approved, A+H+N в одном сеансе)",
        "questions": {
            "q1_contract": "pending: не хуже ли наш контракт апстримного (в апстриме фич нет — контракт единственный наш)",
            "q2_route": "pending: маршрут подтверждён зондом fdec_route/баннерами",
            "q3_invariants": "pending: инварианты дефолта сохранены (биты 32k/160k/200k)",
            "q4_resources": "pending: ресурсы — W18 +7..+48 % tg, W25 паритет",
            "q5_alternatives": "pending: наши патчи уникальны; upstream/main ушёл на 90 коммитов — отдельный мерж",
            "q6_rollback": "pending: revert коммитов; фичи opt-in",
        },
        "alternatives": [
            {"id": "alt-keep-squash", "text": "оставить squash-коммиты f9a86ebf1 — отклонено хозяйкой: правила "
             "мержа требуют матрицу, commitRef и evidence"},
            {"id": "alt-upstream-first", "text": "сначала слить 90 коммитов upstream/main — отложено: по плану "
             "апстрим-мерж идёт перед финальной сеткой (этап 4)"},
            {"id": "alt-no-spr", "text": "оставить списки фич в апстримных файлах — отклонено SrP-правилом; "
             "вынос делает пост-мерж волна"},
        ],
    },
    "acceptance": {
        "status": "pending",
        "gateResult": "not-run",
        "notes": "E1: артефакты merge-plan; ожидается подпись независимого architecture review, затем "
                 "SPR-волна и финальный merge-gate --run-checks",
        "postMergeRefactor": {
            "status": "queued",
            "queueStep": "SPR-волна: q36_feature_map.cuh, q4_feature_map.hpp, nemotron feature_map.cuh",
            "owner": "self (owner-approved)",
            "unblockCondition": "после merge-коммитов sync-ветки",
            "ruleReview": {"date": DATE, "verdict": "unchanged", "reviewer": "self (owner-approved)"},
        },
    },
}

write(f"{TASK}/merge-plan.json", json.dumps(plan, ensure_ascii=False, indent=2) + "\n")

write(f"{EV}/reports.md", """# Отчётные факты W18/W25 (для merge-plan)

- W18: 32k fdec +7.4..12.3 % tg; 160k fp8 fdec +22.1 % tg (16.0 vs 13.1) при неизменном prefill; 200k на
  q4_0 (fp8 не влезал на 8 GiB — диагностическая пара) fdec +48.7 % tg (17.7 vs 11.9); генерация бит-в-бит
  680bed1b736f3ebb4d80b13f9ec2b48817be0b4479a4a3319511e113b310ef14.
- W25: 160k pp -0.24 %, tg -1.9 %; 200k pp +0.65 %, tg +0.82 %; генерация идентична во всех 6 прогонах;
  32k pass; решение progress по прецеденту DIT-STREAM.
- Сборка F:/tmp/build-main-1225 на sm_86: BUILD_RC=0; feature_ledger_test PASS; fdec_decode_golden 0 failed.
- Подробности: docs/workflow/tasks/W18-Q35ALLPORTS-2026-12-25/FULL_RUN_REPORT.md,
  docs/workflow/tasks/W25-FEATUREMAP-2026-12-25/FULL_RUN_REPORT.md.
""")

write(f"{EV}/rollback.md", """# План отката

1. `git revert` merge-коммитов sync/w18-w25-merge (W18, W25) и cherry-pick resident — три коммита истории;
   либо сброс main на bak/main-pre-rewrite (f9a86ebf1) при откате переписывания.
2. Все фичи opt-in: --fdec, --kv fp8, ledger-баннер безвреден; SPR-волна — чистый перенос без изменения
   поведения (reconstruct + сборка + тесты).
3. Откат W26 (KV-стрим) — отдельный revert его коммитов; дефолт --kv-stream off.
""")

write(f"{TASK}/architecture-review-request.md", """# Запрос независимого architecture review (merge-plan W18/W25)

Кандидат: тег `merge-w18w25-candidate` (sync/w18-w25-merge). План: `merge-plan.json` в этом каталоге.
Ревьюер должен быть не автором коммитов (не eXample / не self) и подписать:

1. Контракт: 12 строк matrix, все `ours`; в апстриме (b931c3063) фич нет — контракт единственный наш.
2. Маршрут: подтверждён зондом (`--fdec` -> fdec_route=true) и живыми баннерами.
3. Инварианты: дефолт без флагов не изменён; биты 32k/160k/200k совпадают (sha 680bed1b…).
4. Ресурсы: W18 +7..+48 % tg; W25 паритет 160k/200k.
5. Альтернативы: squash оставлен (отклонено); апстрим-мерж отложен на этап 4; вынос списков в SPR-волну.
6. Откат: revert коммитов; все фичи opt-in.

Подпись (заполнить): reviewer=<имя/UUID>, date=YYYY-MM-DD, verdict=approved,
signature=<sha256 файла docs/workflow/tasks/W18-Q35ALLPORTS-2026-12-25/REVIEW_REPORT.md>,
artifact=docs/workflow/tasks/MERGE-W18W25-2026-12-26/architecture-review-request.md
""")

print("OK rows=%d plan_bytes=%d" % (len(rows), len(json.dumps(plan, ensure_ascii=False))))
