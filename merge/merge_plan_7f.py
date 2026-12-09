#!/usr/bin/env python
"""merge_plan_7f.py — merge-plan.json для UPSTREAM-7F7DDA380 по образцу 209BE8E61 + evidence-якоря.

Запуск из корня репо engine:  python -X utf8 <этот файл>
"""
import copy
import json
import pathlib
import subprocess

REPO = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine")
T = REPO / "docs/workflow/tasks/UPSTREAM-7F7DDA380"
SRC = REPO / "docs/workflow/tasks/UPSTREAM-209BE8E61/merge-plan.json"

OURS = "8dd9e4f1f"
UP = "7f7dda380"
CAND = "sync/upstream-7f7dda380"

SECTIONS = [
    # id, oursAnchor, upAnchor, path, oursAlgo, upAlgo, decision, reason
    ("cmake-tests", "native_expert_down_ref_test", "native_grouped_parity_down_sub8_off",
     "engine/cmake/strata_gpu_engine.cmake",
     "наш тест IQ2-down ref (downs iq2 в эталоне)", "upstream тест down_sub8_off (ENV STRATA_DOWN_SUB8=0)",
     "hybrid", "Разные площади тестов: оба сохраняются (union), конфликт был только в списке целей."),
    ("iq-multi-parity", "types 16..23,29,42,12,13,7,8", "types 10,11,16..",
     "engine/src/kernels/iq_multi_parity.cpp",
     "наши IQ2/IQ3/IQ4-типы", "upstream IQ1_S/IQ1_M (10/11)",
     "hybrid", "Объединение наборов: полный охват IQ1+IQ2+IQ3+IQ4 типов."),
    ("native-grouped-parity", "IQ2/IQ3 pairs + GSQ {19,29} + moe_sh9", "pairs {10,11,18,21}",
     "engine/src/kernels/native_grouped_parity.cpp",
     "наши пары IQ2/IQ3 + GSQ-RCO/moe_sh9", "upstream пары IQ1/GSQ {10,11,18,21}",
     "hybrid", "Объединение: IQ1-пары upstream + наши GSQ/moe_sh9 сохранены."),
    ("gemm-w16-msvc", "#ifdef _WIN32", "#ifdef _MSC_VER",
     "engine/src/prefill/gemm_w16_parity.cu",
     "шире по платформам", "только MSVC (w16 требует MSVC)",
     "upstream", "w16 поддерживается только MSVC; наш вариант шире и неверен для Clang-cl/MinGW."),
    ("moe-fused-iq-down", "без iq_down_format", "GU256: ... || iq_down_format(WT)",
     "engine/src/prefill/moe_fused_iq.cu",
     "наш main был старее", "upstream: IQ2/3 как down на 256-блоках",
     "upstream", "iq_down_format введён апстримом; наш main терял IQ-down на 256-блоках."),
    ("settings-register", "старый реестр", "новый реестр",
     "engine/terminal/data/settings-register.json",
     "старый сгенерированный", "upstream сгенерированный",
     "upstream", "Реестр генерируется tools/settings_register.py; после сборки перегенерировать и сверить --check."),
]


def grep(ref, path, needle):
    r = subprocess.run(["git", "-C", str(REPO), "grep", "-n", "-F", needle, ref, "--", path],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.stdout.strip()


def main():
    plan = json.loads(SRC.read_text(encoding="utf-8"))
    tmpl = plan["matrix"][0]
    (T / "evidence/anchors").mkdir(parents=True, exist_ok=True)

    plan["oursRef"] = OURS
    plan["upstreamRef"] = UP
    plan["candidateRef"] = CAND
    plan["decision"] = "upstream"
    plan["rationale"] = ("Merge 7f7dda380 (+285 коммитов от 209be8e61) в форк-main 8dd9e4f1f: 6 конфликтов; "
                         "cmake/параметров parity — union (наши GSQ + IQ1 upstream), gemm_w16/moe_fused — upstream, "
                         "settings-register — пересобран.")
    rows = []
    for sid, oa, ua, path, oalgo, ualgo, dec, reason in SECTIONS:
        row = copy.deepcopy(tmpl)
        row["id"] = sid
        row["oursAnchor"] = oa
        row["upstreamAnchor"] = ua
        row["anchorLocations"] = {
            "ours": {"ref": OURS, "path": path, "symbol": oa},
            "upstream": {"ref": UP, "path": path, "symbol": ua},
        }
        row["anchorMethod"] = {"method": "symbol-search",
                               "command": ["git", "grep", "-n", "-F", oa, OURS, "--", path],
                               "checkedRefs": [OURS, UP, CAND],
                               "notes": "Якоря сняты read-only; candidate проверяется сборкой."}
        ev_o = f"evidence/anchors/{sid}-ours.txt"
        ev_u = f"evidence/anchors/{sid}-upstream.txt"
        (T / ev_o).write_text(grep(OURS, path, oa) + "\n", encoding="utf-8")
        (T / ev_u).write_text(grep(UP, path, ua) + "\n", encoding="utf-8")
        row["anchorEvidence"] = [ev_o, ev_u]
        row["oursAlgorithm"] = oalgo
        row["upstreamAlgorithm"] = ualgo
        row["decision"] = dec
        row["reason"] = reason
        row["commitRef"] = "50ef0ecca"
        if isinstance(row.get("evidence"), list):
            row["evidence"] = [e for e in row["evidence"] if isinstance(e, dict)]
        rows.append(row)
    plan["matrix"] = rows
    plan["architectureReview"] = {k: v for k, v in plan.get("architectureReview", {}).items()}
    (T / "merge-plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("written", len(rows), "rows")


if __name__ == "__main__":
    main()
