#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Rename the remaining (earlier-wave) partNN parts of engine/src/nemochonk to meaningful names.
Renames the files, rewrites every #include "old.cuh" and the LAYOUT.md table.

    python -X utf8 w13_rename_parts2.py <engine/src/nemochonk>
"""
import pathlib
import sys

RENAME = {
    "cli/main_part01.cuh": "cli/main_parse.cuh",
    "cli/main_part02.cuh": "cli/main_entry.cuh",
    "cpu_mxfp4/cpu_mxfp4_part01.cuh": "cpu_mxfp4/cpu_mxfp4_kernels.cuh",
    "gguf/gguf_part01.cuh": "gguf/gguf_qtypes.cuh",
    "http/http_part01.cuh": "http/http_protocol.cuh",
    "http/http_part02.cuh": "http/http_server.cuh",
    "mmproj/mmproj_part01.cuh": "mmproj/mmproj_encoder.cuh",
    "tekken/tekken_part01.cuh": "tekken/tekken_impl.cuh",
    "tp/tp_part01.cuh": "tp/tp_impl.cuh",
    "pack/nemochonk_bitplane_head_part01.cuh": "pack/nemochonk_bitplane_head_impl.cuh",
    "pack/nemochonk_cpu_kernels_part01.cuh": "pack/nemochonk_cpu_kernels_avx.cuh",
    "pack/nemochonk_cpu_kernels_part02.cuh": "pack/nemochonk_cpu_kernels_gemm.cuh",
    "pack/nemochonk_cpu_kernels_part03.cuh": "pack/nemochonk_cpu_kernels_host.cuh",
    "pack/nemochonk_dsa_mqa_part01.cuh": "pack/nemochonk_dsa_mqa_impl.cuh",
    "pack/nemochonk_engine_part01.cuh": "pack/nemochonk_engine_model.cuh",
    "pack/nemochonk_engine_part02.cuh": "pack/nemochonk_engine_batch.cuh",
    "pack/nemochonk_engine_part03.cuh": "pack/nemochonk_engine_forward.cuh",
    "pack/nemochonk_ep_multigpu_part01.cuh": "pack/nemochonk_ep_planner.cuh",
    "pack/nemochonk_ep_multigpu_part02.cuh": "pack/nemochonk_ep_wire.cuh",
    "pack/nemochonk_ep_multigpu_part03.cuh": "pack/nemochonk_ep_cluster_plan.cuh",
    "pack/nemochonk_ep_multigpu_part04.cuh": "pack/nemochonk_ep_transport.cuh",
    "pack/nemochonk_ep_multigpu_part05.cuh": "pack/nemochonk_ep_executor.cuh",
    "pack/nemochonk_file_part01.cuh": "pack/nemochonk_file_layout.cuh",
    "pack/nemochonk_file_part02.cuh": "pack/nemochonk_file_census.cuh",
    "pack/nemochonk_file_part03.cuh": "pack/nemochonk_file_reader.cuh",
    "pack/nemochonk_gdp_part01.cuh": "pack/nemochonk_gdp_row_tile.cuh",
    "pack/nemochonk_gdp_part02.cuh": "pack/nemochonk_gdp_forward.cuh",
    "pack/nemochonk_grammar_mask_part01.cuh": "pack/nemochonk_grammar_mask_types.cuh",
    "pack/nemochonk_grammar_mask_part02.cuh": "pack/nemochonk_grammar_mask_compile.cuh",
    "pack/nemochonk_grammar_mask_part03.cuh": "pack/nemochonk_grammar_mask_step.cuh",
    "pack/nemochonk_hw_policy_part01.cuh": "pack/nemochonk_hw_policy_sysfs.cuh",
    "pack/nemochonk_main_part01.cuh": "pack/nemochonk_main_util.cuh",
    "pack/nemochonk_main_part02.cuh": "pack/nemochonk_main_plan.cuh",
    "pack/nemochonk_main_part03.cuh": "pack/nemochonk_main_serve.cuh",
    "pack/nemochonk_moe_tc_part01.cuh": "pack/nemochonk_moe_tc_kernels.cuh",
    "pack/nemochonk_pack_verifier_part01.cuh": "pack/nemochonk_pack_verify_io.cuh",
    "pack/nemochonk_pack_verifier_part02.cuh": "pack/nemochonk_pack_verify_schema.cuh",
    "pack/nemochonk_pack_verifier_part03.cuh": "pack/nemochonk_pack_verify_report.cuh",
    "pack/nemochonk_prefix_cache_part01.cuh": "pack/nemochonk_prefix_cache_pages.cuh",
    "pack/nemochonk_prefix_cache_part02.cuh": "pack/nemochonk_prefix_cache_layers.cuh",
    "pack/nemochonk_spec_graph_part01.cuh": "pack/nemochonk_spec_draft_head.cuh",
    "pack/nemochonk_spec_graph_part02.cuh": "pack/nemochonk_spec_rollback.cuh",
    "pack/nemochonk_spec_graph_part03.cuh": "pack/nemochonk_spec_dmpt5.cuh",
    "pack/nemochonk_suffix_drafter_part01.cuh": "pack/nemochonk_suffix_automaton.cuh",
    "pack/nemochonk_tekken_part01.cuh": "pack/nemochonk_tekken_config.cuh",
    "pack/nemochonk_tekken_part02.cuh": "pack/nemochonk_tekken_unicode.cuh",
    "pack/nemochonk_tekken_part03.cuh": "pack/nemochonk_tekken_bpe.cuh",
    "pack/nemochonk_tier1_accel_part01.cuh": "pack/nemochonk_tier1_kernels.cuh",
    "pack/nemochonk_tier1_accel_part02.cuh": "pack/nemochonk_tier1_dequant.cuh",
    "pack/nemochonk_tier1_accel_part03.cuh": "pack/nemochonk_tier1_bucketed_moe.cuh",
    "pack/nemochonk_tier1_accel_part04.cuh": "pack/nemochonk_tier1_dsa_indexer.cuh",
    "pack/nemochonk_tier_store_part01.cuh": "pack/nemochonk_tier_store_util.cuh",
    "pack/nemochonk_tier_store_part02.cuh": "pack/nemochonk_tier_store_slots.cuh",
    "pack/nemochonk_tier_store_part03.cuh": "pack/nemochonk_tier_store_evict.cuh",
}


def main():
    root = pathlib.Path(sys.argv[1])
    by_base = {pathlib.Path(o).name: pathlib.Path(n).name for o, n in RENAME.items()}
    for old, new in RENAME.items():
        po, pn = root / old, root / new
        if not po.exists():
            raise SystemExit("missing %s" % old)
        if pn.exists():
            raise SystemExit("target exists %s" % new)
    for old, new in RENAME.items():
        (root / old).rename(root / new)
    # header line of each renamed part
    for old, new in RENAME.items():
        p = root / new
        t = p.read_bytes().decode("utf-8")
        i = t.find("\n")
        t = t[:i + 1].replace(pathlib.Path(old).name, pathlib.Path(new).name) + t[i + 1:]
        p.write_bytes(t.encode("utf-8"))
    # every include of the old names
    n_inc = 0
    for f in root.rglob("*"):
        if f.suffix not in (".cuh", ".cu", ".cpp", ".hpp", ".inc", ".h") or not f.is_file():
            continue
        t = f.read_bytes().decode("utf-8", "replace")
        o = t
        for ob, nb in by_base.items():
            t = t.replace('#include "%s"' % ob, '#include "%s"' % nb)
        if t != o:
            f.write_bytes(t.encode("utf-8"))
            n_inc += 1
    lp = root / "LAYOUT.md"
    t = lp.read_bytes().decode("utf-8")
    for ob, nb in by_base.items():
        t = t.replace(ob, nb)
    lp.write_bytes(t.encode("utf-8"))
    print("renamed %d parts, include files touched %d, LAYOUT updated" % (len(RENAME), n_inc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
