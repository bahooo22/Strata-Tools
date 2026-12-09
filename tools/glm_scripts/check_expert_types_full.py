#!/usr/bin/env python3
"""Статическая проверка полного routed-expert контракта типов 10/11/18/21."""
from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from pathlib import Path


for stream in (sys.stdout, sys.stderr):
    reconfigure = getattr(stream, "reconfigure", None)
    if reconfigure is not None:
        reconfigure(encoding="utf-8")


def function_body(text: str, head: str) -> str:
    start = text.index(head)
    depth = 0
    brace = text.index("{", start)
    for index in range(brace, len(text)):
        if text[index] == "{":
            depth += 1
        elif text[index] == "}":
            depth -= 1
            if depth == 0:
                return text[brace:index + 1]
    raise ValueError(head)


def macro_set(text: str, name: str) -> set[int]:
    match = re.search(r"^#define " + re.escape(name) + r"\(X\) (.*)$", text, re.M)
    if match is None:
        raise ValueError(name)
    return {int(value) for value in re.findall(r"X\((\d+)\)", match.group(1))}


def specialization_set(text: str, name: str) -> set[int]:
    return {int(value) for value in re.findall(r"template<> struct " + re.escape(name) + r"<(\d+)>", text)}


def literal_assignment(tree: ast.AST, name: str):
    for node in getattr(tree, "body", []):
        if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == name for target in node.targets):
            return node.value
    raise ValueError(name)


def nested_dict(node: ast.AST, key: str) -> ast.AST:
    for item_key, value in zip(node.keys, node.values):
        if isinstance(item_key, ast.Constant) and item_key.value == key:
            return value
    raise ValueError(key)


def frozen_set_literal(node: ast.AST) -> set[int]:
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "frozenset":
        return set(ast.literal_eval(node.args[0]))
    return set(ast.literal_eval(node))


def measure(repo: Path) -> dict:
    iq = (repo / "engine/src/kernels/cuda/iq_kernels.cu").read_text(encoding="utf-8")
    gu = macro_set(iq, "STRATA_GU_FMTS")
    down = macro_set(iq, "STRATA_D_FMTS")
    mmvq = macro_set(iq, "STRATA_MMVQ_FMTS")
    fmt = specialization_set(iq, "Fmt")
    fmt |= {int(value) for value in re.findall(r"STRATA_TQP_FMT\((\d+)\)", iq)}
    split = specialization_set(iq, "Split")
    ksplit = {int(value) for value in re.findall(r"kSplit<(\d+)> = true", iq)}
    dq = {int(value) for value in re.findall(r"case (\d+): dq_", function_body(iq, "void dq_dispatch"))}
    row_bytes = {int(value) for value in re.findall(r"case (\d+): return", function_body(iq, "size_t iq_row_bytes"))}
    is_iq = {int(value) for value in re.findall(r"t == (\d+)", function_body(iq, "bool is_iq(int t)"))}

    q36_tree = ast.parse((repo / "terminal/strata_control/q36_types.py").read_text(encoding="utf-8"))
    q36_gu = frozen_set_literal(literal_assignment(q36_tree, "EXPERT_GATE_UP"))
    q36_down = frozen_set_literal(literal_assignment(q36_tree, "EXPERT_DOWN"))

    intake_tree = ast.parse((repo / "terminal/tools/qwen4_intake.py").read_text(encoding="utf-8"))
    backend = literal_assignment(intake_tree, "BACKEND_LISTS")
    cuda = nested_dict(backend, "cuda")
    intake = {}
    for key in ("gu", "down", "is_iq"):
        intake[key] = ast.literal_eval(nested_dict(cuda, key))

    required = {10, 11, 18, 21}
    checks = {
        "requiredInGu": required <= gu,
        "requiredInDown": required <= down,
        "requiredInMmvq": required <= mmvq,
        "requiredHaveFmt": required <= fmt,
        "requiredHaveSplit": required <= split,
        "requiredHaveSplitFlag": required <= ksplit,
        "requiredHaveDq": required <= dq,
        "requiredHaveRowBytes": required <= row_bytes,
        "requiredAreIq": required <= is_iq,
        "allGuHaveFmt": gu <= fmt,
        "allDownHaveFmt": down <= fmt,
        "allMmvqHaveFmt": mmvq <= fmt,
        "allSplitFlagsHaveImpl": ksplit <= split,
        "q36GuMatches": q36_gu == gu,
        "q36DownMatches": q36_down == down,
        "intakeGuMatches": intake["gu"] == gu,
        "intakeDownMatches": intake["down"] == down,
        "intakeIqMatches": intake["is_iq"] == is_iq,
        "q3DotPresent": "vec_dot_q3_K_q8_1" in iq,
        "q3ScalePresent": "q3_k_scale_at" in iq,
        "safeLoadPresent": "ld_i32_b2_or_b4" in iq,
        "q2LocalContractPreserved": "constexpr int VDR_Q2_K = 1" in iq and "ipb = QI2_K / VDR_Q2_K" in iq,
        "downSub8Preserved": "STRATA_DOWN_SUB8" in iq and "int allow_sub8" in iq,
        "fusedHas10And11": "L.gu_type == 10 || L.gu_type == 11" in iq,
        "downLdsHas18And21": "L.d_type == 18 || L.d_type == 21" in iq,
        "uniqueFmt": len(re.findall(r"template<> struct Fmt<(\d+)>", iq) + re.findall(r"STRATA_TQP_FMT\((\d+)\)", iq)) == len(fmt),
        "uniqueSplit": len(re.findall(r"template<> struct Split<(\d+)>", iq)) == len(split),
    }
    violations = [name for name, ok in checks.items() if not ok]
    return {
        "summary": {"checks": len(checks), "passed": len(checks) - len(violations), "violations": len(violations)},
        "sets": {"gu": sorted(gu), "down": sorted(down), "mmvq": sorted(mmvq), "fmt": sorted(fmt), "split": sorted(split)},
        "checks": checks,
        "violations": violations,
    }


def selftest() -> int:
    sample = "#define STRATA_GU_FMTS(X) X(10) X(11)\ntemplate<> struct Fmt<10> { };\n"
    assert macro_set(sample, "STRATA_GU_FMTS") == {10, 11}
    assert specialization_set(sample, "Fmt") == {10}
    print("check_expert_types_full --selftest: ok")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Статическая проверка routed-expert типов 10/11/18/21")
    parser.add_argument("--repo", type=Path)
    parser.add_argument("--json", type=Path)
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        return selftest()
    if args.repo is None:
        parser.error("--repo обязателен")
    result = measure(args.repo)
    text = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.json:
        args.json.write_text(text, encoding="utf-8", newline="\n")
    print(text, end="")
    return 1 if result["violations"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
