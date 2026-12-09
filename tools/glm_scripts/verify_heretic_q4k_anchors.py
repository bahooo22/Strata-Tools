#!/usr/bin/env python3
"""Пересъём якорей задачи F (heretic Q4_K down) по реальному дереву engine.

Ничего не пишет в дерево: только читает и печатает строки с номерами.
Запуск: python verify_heretic_q4k_anchors.py
"""
from __future__ import annotations

import pathlib
import re
import sys

ENGINE = pathlib.Path(r"E:\eXample\Documents\Source\Github\Strata-3060Ti\engine")

# файл -> список (метка, номер строки)
SHOW = {
    r"src\kernels\cuda\iq_kernels.cu": [
        ("GU_FMTS", 848), ("GU_FMTS+", 849), ("D_FMTS ifdef", 853), ("D_FMTS q6k", 855),
        ("D_FMTS else", 857), ("MMVQ_FMTS", 859), ("Fmt<12>", 815), ("kSplit<12>", 1432),
        ("is_iq", 3381), ("d_qk", 3390), ("iq_row_bytes case 12", 5337),
        ("native_expert_supported", 5480), ("STRATA_DOWN switch", 6527), ("default exit", 6530),
    ],
    r"src\kernels\native_grouped_parity.cpp": [
        ("block_values 12", 70), ("random_rows k-quants", 82),
        ("down list 512x256", 407), ("down list 2560x640", 413),
    ],
    r"src\qwen35\q36_engine.cu": [("load gate text", 1290)],
    r"src\prefill\moe_ws.cu": [("supported()", 73), ("no kernel msg", 160)],
    r"sycl\src\kernels\cuda\iq_kernels.dp.cpp": [("SYCL D_FMTS", 941), ("SYCL MMVQ", 942)],
    r"sycl\src\kernels\native_grouped_parity.cpp": [("SYCL parity down 512", 704),
                                                     ("SYCL parity down 640", 709)],
    r"metal\src\engine\iq_host.cpp": [("metal gu_qk", 22), ("metal d_qk", 31)],
    r"src\program\generate.cpp": [("preflight native_expert_supported", 4588)],
}

# все числовые списки down-типов, заданные списком literal-ов
LISTS = re.compile(r"(?:for\s*\(\s*int\s+d?t_[a-z]*\s*:|for\s*\(\s*int\s+dt\s*:|\bdts?\s*=\s*\[\s*\{)"
                   r"|\bSTRATA_D_FMTS\b|\bd_qk\b|\bdown type\b|\bSTRATA_DOWN\b|\bd_type ==\b")


def show(rel: str, marks: list[tuple[str, int]]) -> None:
    p = ENGINE / rel
    if not p.exists():
        print(f"!! НЕТ ФАЙЛА: {rel}")
        return
    lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
    print(f"\n### {rel}  ({len(lines)} строк)")
    for label, n in marks:
        if 1 <= n <= len(lines):
            print(f"  {label:26} :{n}: {lines[n - 1].strip()[:150]}")
        else:
            print(f"  {label:26} :{n}: <вне файла>")


def main() -> int:
    for rel, marks in SHOW.items():
        show(rel, marks)

    print("\n### grep: строки со списками down-типов / STRATA_D_FMTS / d_qk / down type")
    roots = [ENGINE / "src", ENGINE / "sycl", ENGINE / "metal", ENGINE / "tests",
             ENGINE / "tools", ENGINE / "docs"]
    hits = 0
    for root in roots:
        if not root.exists():
            continue
        for p in sorted(root.rglob("*")):
            if not p.is_file() or p.suffix.lower() not in {
                    ".cu", ".cpp", ".hpp", ".h", ".metal", ".py", ".md", ".txt", ".sh", "dockerfile"}:
                continue
            try:
                lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                continue
            for i, line in enumerate(lines, 1):
                if not LISTS.search(line):
                    continue
                if "{" not in line and "D_FMTS" not in line and "d_qk" not in line \
                        and "down type" not in line and "STRATA_DOWN" not in line \
                        and "d_type ==" not in line:
                    continue
                hits += 1
                print(f"  {p.relative_to(ENGINE)}:{i}: {line.strip()[:160]}")
    print(f"\nвсего кандидатов: {hits}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
