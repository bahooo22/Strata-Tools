#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""W13 normalization: bring merged nemochonk/ncx/ncsy/dense_tc parts to <=600 lines and split
the dense_tc K256 cp.async part (which carried two upstream blocks) into two.

    python -X utf8 w13_norm_parts.py trim  <repo>
    python -X utf8 w13_norm_parts.py split <repo>
"""
import pathlib
import sys

TRIM = [
    "engine/src/nemochonk/sycl/ncsy/ncsy_main_part01.cuh",
    "engine/src/nemochonk/ncx/ncx_main_part01.cuh",
    "engine/src/nemochonk/engine/engine_part01.cuh",
    "engine/src/nemochonk/engine/engine_part02.cuh",
    "engine/src/nemochonk/engine/engine_part08.cuh",
    "engine/src/nemochonk/tests/unit_test_part04.cuh",
]
LIMIT = 600


def trim(repo: pathlib.Path):
    for rel in TRIM:
        p = repo / rel
        raw = p.read_bytes()
        lines = raw.splitlines(keepends=True)
        n0 = len(lines)
        removed = 0
        i = len(lines) - 1
        while len(lines) > LIMIT and i >= 1:
            if lines[i].strip() == b"":
                del lines[i]
                removed += 1
            i -= 1
        p.write_bytes(b"".join(lines))
        print("%s: %d -> %d (-%d)" % (rel, n0, len(lines), removed))


def split(repo: pathlib.Path):
    d = repo / "engine/src/kernels/cuda/dense_tc"
    src = (d / "dense_i8_tc_k256_cpasync.cuh").read_bytes().decode("utf-8")
    lines = src.splitlines(keepends=True)
    nl = "\r\n" if lines[0].endswith("\r\n") else "\n"
    # boundary: first line of the row-scaled W8A8 block ("#if !defined(__HIPCC__)" after the K256 kernel close)
    cut = None
    for i, l in enumerate(lines):
        if l.startswith("#if !defined(__HIPCC__)") and i > 200:
            cut = i
            break
    if cut is None:
        raise SystemExit("k256 split: W8A8 block start not found")
    head = lines[:cut]
    while head and head[-1].strip() == "":
        head.pop()
    tail = lines[cut:]
    hdr = [
        "// dense_tc: dense_i8_tc_w8a8_row.cuh - row-scaled W8A8 dense trunk verify (PF_GEMM_W8A8): "
        "cp.async helpers, Q8_0/Q6_K row repack kernels, dense_w8a8_row_tc_kernel and dense_i8_tc_w8a8_prepare" + nl,
        nl,
        "#pragma once" + nl,
        nl,
    ]
    (d / "dense_i8_tc_w8a8_row.cuh").write_bytes(("".join(hdr) + "".join(tail)).encode("utf-8"))
    (d / "dense_i8_tc_k256_cpasync.cuh").write_bytes("".join(head).encode("utf-8"))
    entry = d / "dense_i8_tc.cu"
    t = entry.read_bytes().decode("utf-8")
    inc = '#include "dense_i8_tc_k256_cpasync.cuh"' + nl
    if '#include "dense_i8_tc_w8a8_row.cuh"' not in t:
        if inc not in t:
            raise SystemExit("k256 include line not found in dense_i8_tc.cu")
        t = t.replace(inc, inc + '#include "dense_i8_tc_w8a8_row.cuh"' + nl, 1)
        entry.write_bytes(t.encode("utf-8"))
    print("k256 split: k256=%d lines, w8a8_row=%d lines" % (len(head), len(hdr) + len(tail)))


def main():
    repo = pathlib.Path(sys.argv[2])
    if sys.argv[1] == "trim":
        trim(repo)
    elif sys.argv[1] == "split":
        split(repo)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
