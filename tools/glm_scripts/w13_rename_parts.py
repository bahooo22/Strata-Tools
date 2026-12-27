#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Give the W13 nemochonk/ncx/ncsy split parts meaningful names (no more partNN).
Renames the files, rewrites the entries' #include lines and the LAYOUT.md table.

    python -X utf8 w13_rename_parts.py <engine/src/nemochonk>
"""
import pathlib
import sys

RENAME = {
    # engine/engine.cu
    "engine/engine_part01.cuh": "engine/engine_common.cuh",
    "engine/engine_part02.cuh": "engine/engine_impl.cuh",
    "engine/engine_part03.cuh": "engine/engine_loaders.cuh",
    "engine/engine_part04.cuh": "engine/engine_expert_residency.cuh",
    "engine/engine_part05.cuh": "engine/engine_expert_swap.cuh",
    "engine/engine_part06.cuh": "engine/engine_expert_admit.cuh",
    "engine/engine_part07.cuh": "engine/engine_load.cuh",
    "engine/engine_part08.cuh": "engine/engine_load_cvec.cuh",
    "engine/engine_part09.cuh": "engine/engine_reset_state.cuh",
    "engine/engine_part10.cuh": "engine/engine_forward.cuh",
    "engine/engine_part11.cuh": "engine/engine_mtp_vision.cuh",
    # tests/unit_test.cpp
    "tests/unit_test_part01.cuh": "tests/unit_test_core.cuh",
    "tests/unit_test_part02.cuh": "tests/unit_test_kquant.cuh",
    "tests/unit_test_part03.cuh": "tests/unit_test_mqa_prefix.cuh",
    "tests/unit_test_part04.cuh": "tests/unit_test_sampling.cuh",
    "tests/unit_test_part05.cuh": "tests/unit_test_mtp_tekken.cuh",
    "tests/unit_test_part06.cuh": "tests/unit_test_split_serve.cuh",
    # ncx/ncx_main.cu
    "ncx/ncx_main_part01.cuh": "ncx/ncx_main_common.cuh",
    "ncx/ncx_main_part02.cuh": "ncx/ncx_main_engine_decl.cuh",
    "ncx/ncx_main_part03.cuh": "ncx/ncx_main_load.cuh",
    "ncx/ncx_main_part04.cuh": "ncx/ncx_main_experts_setup.cuh",
    "ncx/ncx_main_part05.cuh": "ncx/ncx_main_expert_tier.cuh",
    "ncx/ncx_main_part06.cuh": "ncx/ncx_main_kv_pool.cuh",
    "ncx/ncx_main_part07.cuh": "ncx/ncx_main_prefill.cuh",
    "ncx/ncx_main_part08.cuh": "ncx/ncx_main_layers.cuh",
    "ncx/ncx_main_part09.cuh": "ncx/ncx_main_forward.cuh",
    "ncx/ncx_main_part10.cuh": "ncx/ncx_main_entry.cuh",
    "ncx/ncx_main_part11.cuh": "ncx/ncx_main_entry_tail.cuh",
    # sycl/ncsy/ncsy_main.cpp
    "sycl/ncsy/ncsy_main_part01.cuh": "sycl/ncsy/ncsy_main_benches.cuh",
    "sycl/ncsy/ncsy_main_part02.cuh": "sycl/ncsy/ncsy_main_entry.cuh",
    # sycl/ncsy/ncsy_engine.cpp
    "sycl/ncsy/ncsy_engine_part01.cuh": "sycl/ncsy/ncsy_engine_gguf.cuh",
    "sycl/ncsy/ncsy_engine_part02.cuh": "sycl/ncsy/ncsy_engine_state.cuh",
    "sycl/ncsy/ncsy_engine_part03.cuh": "sycl/ncsy/ncsy_engine_layers.cuh",
    # sycl/ncsy/ncsy_kernels.hpp
    "sycl/ncsy/ncsy_kernels_part01.cuh": "sycl/ncsy/ncsy_kernels_types.cuh",
    "sycl/ncsy/ncsy_kernels_part02.cuh": "sycl/ncsy/ncsy_kernels_gemv_s4.cuh",
    "sycl/ncsy/ncsy_kernels_part03.cuh": "sycl/ncsy/ncsy_kernels_lc_dot.cuh",
    "sycl/ncsy/ncsy_kernels_part04.cuh": "sycl/ncsy/ncsy_kernels_ops.cuh",
    # sycl/ncsy/ncsy_moe.cpp
    "sycl/ncsy/ncsy_moe_part01.cuh": "sycl/ncsy/ncsy_moe_layer.cuh",
    # ncx/ncx_kernels.cu
    "ncx/ncx_kernels_part01.cuh": "ncx/ncx_kernels_decode.cuh",
    "ncx/ncx_kernels_part02.cuh": "ncx/ncx_kernels_experts.cuh",
    "ncx/ncx_kernels_part03.cuh": "ncx/ncx_kernels_prep.cuh",
    "ncx/ncx_kernels_part04.cuh": "ncx/ncx_kernels_gdp_topk.cuh",
    # ncx/ncx_vision_cpu.cpp
    "ncx/ncx_vision_cpu_part01.cuh": "ncx/ncx_vision_cpu_impl.cuh",
    # kernels/kernels.cu
    "kernels/kernels_part01.cuh": "kernels/kernels_common.cuh",
    "kernels/kernels_part02.cuh": "kernels/kernels_norm.cuh",
    "kernels/kernels_part03.cuh": "kernels/kernels_linear.cuh",
    "kernels/kernels_part04.cuh": "kernels/kernels_fp8.cuh",
    "kernels/kernels_part05.cuh": "kernels/kernels_gdp_conv.cuh",
    "kernels/kernels_part06.cuh": "kernels/kernels_gdp_wy.cuh",
    "kernels/kernels_part07.cuh": "kernels/kernels_gdp_fused_kv.cuh",
    "kernels/kernels_part08.cuh": "kernels/kernels_dsa_mqa.cuh",
    "kernels/kernels_part09.cuh": "kernels/kernels_mqa_router.cuh",
    "kernels/kernels_part10.cuh": "kernels/kernels_mxfp4.cuh",
    "kernels/kernels_part11.cuh": "kernels/kernels_mxfp4_grouped.cuh",
    # kernels/kquant_kernels.cu
    "kernels/kquant_kernels_part01.cuh": "kernels/kquant_kernels_helpers.cuh",
    "kernels/kquant_kernels_part02.cuh": "kernels/kquant_kernels_dot.cuh",
    "kernels/kquant_kernels_part03.cuh": "kernels/kquant_kernels_launch.cuh",
}
ENTRIES = ["engine/engine.cu", "tests/unit_test.cpp", "ncx/ncx_main.cu", "sycl/ncsy/ncsy_main.cpp",
           "sycl/ncsy/ncsy_engine.cpp", "sycl/ncsy/ncsy_kernels.hpp", "sycl/ncsy/ncsy_moe.cpp",
           "ncx/ncx_kernels.cu", "ncx/ncx_vision_cpu.cpp", "kernels/kernels.cu", "kernels/kquant_kernels.cu"]


def main():
    root = pathlib.Path(sys.argv[1])
    # 1. rename files
    for old, new in RENAME.items():
        po, pn = root / old, root / new
        if not po.exists():
            raise SystemExit("missing %s" % old)
        if pn.exists():
            raise SystemExit("target exists %s" % new)
    for old, new in RENAME.items():
        (root / old).rename(root / new)
    # 1b. part header line: // <feat>: <old basename> - ... -> new basename
    for old, new in RENAME.items():
        p = root / new
        t = p.read_bytes().decode("utf-8")
        ob, nb = pathlib.Path(old).name, pathlib.Path(new).name
        i = t.find("\n")
        first = t[:i + 1]
        t = first.replace(ob, nb) + t[i + 1:]
        p.write_bytes(t.encode("utf-8"))
    # 2. entries: rewrite #include "<old basename>" -> "<new basename>"
    by_base = {pathlib.Path(o).name: pathlib.Path(n).name for o, n in RENAME.items()}
    for e in ENTRIES:
        p = root / e
        t = p.read_bytes().decode("utf-8")
        for o, n in by_base.items():
            t = t.replace('#include "%s"' % o, '#include "%s"' % n)
        p.write_bytes(t.encode("utf-8"))
    # 3. LAYOUT.md: replace old basenames everywhere
    lp = root / "LAYOUT.md"
    t = lp.read_bytes().decode("utf-8")
    for o, n in by_base.items():
        t = t.replace(o, n)
    t = t.replace("entry + ten parts", "entry + eleven parts")
    t = t.replace("entry + five parts", "entry + six parts")
    lp.write_bytes(t.encode("utf-8"))
    print("renamed %d parts, entries %d, LAYOUT updated" % (len(RENAME), len(ENTRIES)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
