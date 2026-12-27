#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Rewrite the header line of every split part in engine/src/nemochonk so it says what is inside:
    // <feat>: <name> - part NN of the <stem> split. <what is inside>
(the text comes from the DESCRIPTIONS table below, checked against the header format).

    python -X utf8 w13_part_headers.py <engine/src/nemochonk> [--apply]
"""
import pathlib
import re
import sys

HDR = re.compile(r"^// (\w+): ([\w.]+) - part (\d+) of the (\w+) split\r?\n?$")

D = {
    "engine_common.cuh": "common includes, tc/SM probe and host bf16/fp8 converters",
    "engine_impl.cuh": "PeerCtx and struct NcEngine::Impl (rings, slots, per-layer state)",
    "engine_loaders.cuh": "GGUF/safetensors block-32 linear loaders, stacked GDP projections, placed expert loader",
    "engine_expert_residency.cuh": "MXFP4 expert placement: host arena, pinned/parallel load, VRAM upload",
    "engine_expert_swap.cuh": "expert pool: LRU admission, async copy_stream swap, slab kernels, router-fence maps",
    "engine_expert_admit.cuh": "expert admission policy (admit/evict) and graph-capture safe events",
    "engine_load.cuh": "NcEngine::unload and load_local: host-link probe, weights/state load",
    "engine_load_cvec.cuh": "load_local continuation: control-vector (Cvec) load and shared snapshot",
    "engine_reset_state.cuh": "NcEngine::reset_state",
    "engine_forward.cuh": "prefix checkpoints, forward_tokens/and_sample/embeddings, forward_input_impl",
    "engine_mtp_vision.cuh": "MTP steps (greedy/sample/split), mmproj vision encode",
    "unit_test_core.cuh": "base helpers and cvec/mxfp4/gdp/dsa parity tests",
    "unit_test_kquant.cuh": "grouped mxfp4, SK parity, parallel router, kquant parity, fused q8 epilogues",
    "unit_test_mqa_prefix.cuh": "mqa16/256k dsa topk, peer direct, q8_1 subnormal, prefix kv, elastic vmm tests",
    "unit_test_sampling.cuh": "eProf peer, gumbel clamp, gpu sampling, mxfp4 tc grouped, mmproj, dsa indexer tc",
    "unit_test_mtp_tekken.cuh": "dsa kv quant parity, mtp spec sampling (single/chain), tekken turns/tools",
    "unit_test_split_serve.cuh": "gdp warp fast paths, prefix split, decode serve path, split q6/policy/refill/live",
    "ncx_main_common.cuh": "defines, timers, host memory queries, host bf16/f32 converters, pp dp4a flag",
    "ncx_main_engine_decl.cuh": "struct Engine members: pp/borrow arena, staging, tier pointers",
    "ncx_main_load.cuh": "Engine::load",
    "ncx_main_experts_setup.cuh": "Engine::alloc_row_scratch, setup_experts",
    "ncx_main_expert_tier.cuh": "expert tier tables and hot-pool bookkeeping",
    "ncx_main_kv_pool.cuh": "shrink/restore hot pool for KV, ensure_kv_for, pp_begin",
    "ncx_main_prefill.cuh": "pp_end, ensure_stage, fetch_experts_batch, prefill_super/prompt",
    "ncx_main_layers.cuh": "Engine::reset, run_gdp, run_dsa",
    "ncx_main_forward.cuh": "Engine::forward, logits, top64, parse_ids, cmd_info, cmd_s5check",
    "ncx_main_entry.cuh": "k_vmm_fill, ncx_vmmtest and main: argv, serve, image, short commands",
    "ncx_main_cmds.cuh": "main command branches: kbench, spec, longctx, bench, gen, run/dumptaps, golden",
    "ncx_kernels_decode.cuh": "fwht128 helpers, codec decode to BF16, embedding gather, decode kernels",
    "ncx_kernels_experts.cuh": "latent prep, codec-aware routed expert kernels (w1/act/w2/combine)",
    "ncx_kernels_prep.cuh": "relayout S8, xprep, act prep, q8 gemv launches",
    "ncx_kernels_gdp_topk.cuh": "topk_det, gdp prefill/verify/commit launchers, wide-step kernels",
    "ncx_vision_cpu_impl.cuh": "CPU Pixtral vision encoder: worker pool, AVX2/AVX512 unpack",
    "ncsy_main_benches.cuh": "topk64, selftests and microbenches (iq/topk/gemv/i8/s4/xmx/decode-check)",
    "ncsy_main_entry.cuh": "bench_launch, cmd_info, auto_find_dmtp5, strata_entry, main",
    "ncsy_engine_gguf.cuh": "device selector, repack S8/S4, GGUF transpose/stage/split",
    "ncsy_engine_state.cuh": "alloc_state, reset, pp arena/borrow, layer coeff helpers",
    "ncsy_engine_layers.cuh": "gdp/dsa/dense_ffn/moe layers, vram expert bookkeeping, promotions",
    "ncsy_kernels_types.cuh": "kernel helpers: block sizes, bf16/f16 conversions, sub-group macros",
    "ncsy_kernels_gemv_s4.cuh": "S4 dequant dots and gemv launches (M=1 and multi-row)",
    "ncsy_kernels_lc_dot.cuh": "low-code dot helpers and multi-row gemv for the lc codec",
    "ncsy_kernels_ops.cuh": "wide read/rms/layernorm rows, wide write, relu2, scale/add ops",
    "ncsy_moe_layer.cuh": "Engine::stage_slots, moe_early_start/finish, moe_layer",
    "kernels_common.cuh": "device SM query, bf16/f32 device converters, fp32-prefill probe",
    "kernels_norm.cuh": "rmsnorm, layernorm, clamped relu2, bf16 add",
    "kernels_linear.cuh": "small bf16 gemv, WMMA bf16 gemm, nc_bf16_linear",
    "kernels_fp8.cuh": "fp8 block-32 gemv/dequant, q8_1 pack, dot16/q8 dp4a",
    "kernels_gdp_conv.cuh": "gdp conv1d silu kernels and recurrence",
    "kernels_gdp_wy.cuh": "gdp WY prepare/factor/store/invert helpers",
    "kernels_gdp_fused_kv.cuh": "gdp t1 fused kernel and KV cache appends (fp16/q8/q4)",
    "kernels_dsa_mqa.cuh": "dsa finish, indexer topk, mqa split/merge attention",
    "kernels_mqa_router.cuh": "mqa tiled TC attention and MoE router top-k helpers",
    "kernels_mxfp4.cuh": "mxfp4 dot helpers, batched experts, w1 act grouped",
    "kernels_mxfp4_grouped.cuh": "grouped mxfp4 experts, fwht64 q8_1 quant, sk gemv",
    "kquant_kernels_helpers.cuh": "kquant scalar helpers, warp sums, loads",
    "kquant_kernels_dot.cuh": "warp dot q5_0/q5_1 dispatch, row-bytes table",
    "kquant_kernels_launch.cuh": "q8 store, kquant gemv and dequant launchers",
    "main_parse.cuh": "arg parsers and logit sampling helper",
    "main_entry.cuh": "main: CLI dispatch of generation/serve/bench",
    "http_protocol.cuh": "socket helpers, server config, JSON value/parser, escaping, UTF-8 flush",
    "http_server.cuh": "chat message text extraction and the OpenAI HTTP server loop",
    "cpu_mxfp4_kernels.cuh": "ISA probe, e8m0/bf16 rounding, scalar kernels",
    "gguf_qtypes.cuh": "GGUF quant type names/sizes and block geometry",
    "mmproj_encoder.cuh": "softmax rows kernel, config parse, NcMmprojEncoder",
    "tekken_impl.cuh": "TekkenTokenizer implementation",
    "tp_impl.cuh": "TP transport: Result/confidence, stage/begin/candidate",
    "nemochonk_bitplane_head_impl.cuh": "ProgressiveBitplaneLmHead and bitplane pass kernels",
    "nemochonk_cpu_kernels_avx.cuh": "AVX2 unpack kernels (2-bit/nibble/flags) and subgroup unpack",
    "nemochonk_cpu_kernels_gemm.cuh": "quantized CPU gemm tile (gemm_sk_tile, cpu_gemm_quant_impl)",
    "nemochonk_cpu_kernels_host.cuh": "CPU affinity/topology helpers, sysfs reads, mxFP4 bench",
    "nemochonk_dsa_mqa_impl.cuh": "DSA indexer/MQA kernels: KV page storage, gather, append, topk",
    "nemochonk_engine_model.cuh": "model weights topology/validate, layer name parse, bucket width",
    "nemochonk_engine_batch.cuh": "NemoChonkBatchEngine init, workspace, graphs, bucket descriptors, resets",
    "nemochonk_engine_forward.cuh": "batch engine forward: eager window, long prefill chunk, continuous batch",
    "nemochonk_ep_planner.cuh": "EP planner: pinned buffers, expert items, skew, MoE dims",
    "nemochonk_ep_wire.cuh": "EP wire format: dequant superblock, quantized matmul, f32 wire compress",
    "nemochonk_ep_cluster_plan.cuh": "EpClusterPlan summary, EpDisjointPlanner plan",
    "nemochonk_ep_transport.cuh": "LatentEpTransport: pinned ring, P2P, worker loop",
    "nemochonk_ep_executor.cuh": "EpShortcutMoEExecutor: shared expert shards, forward_layer",
    "nemochonk_file_layout.cuh": "pack file geometry: header frame, multipart suffix, part paths, exact reads",
    "nemochonk_file_census.cuh": "trunk census: infer config, shapes, manifest data, trunk aliases",
    "nemochonk_file_reader.cuh": "NemoChonkPackReader: open/close, section reads",
    "nemochonk_gdp_row_tile.cuh": "GDP row-tile kernels (device/cpu), conv1d row",
    "nemochonk_gdp_forward.cuh": "GDP forward: fused in proj, WY chunk64, mamba2 gated rmsnorm, lazy commit",
    "nemochonk_grammar_mask_types.cuh": "JSON mask lexer states/types and helpers",
    "nemochonk_grammar_mask_compile.cuh": "JSON schema mask compile: enum trie, object schema, vocabulary index",
    "nemochonk_grammar_mask_step.cuh": "JSON mask stepping: token/byte steps and allowed bitset",
    "nemochonk_hw_policy_sysfs.cuh": "hw policy host helpers: sysfs reads, PCI BDF/arch suffix checks, env set",
    "nemochonk_main_util.cuh": "pack tool utils: timers, host memory query, tiny JSON accessors",
    "nemochonk_main_plan.cuh": "GPU plan summary/compute and gpu-plan/selftest commands",
    "nemochonk_main_serve.cuh": "bench command, serve config/state, socket and HTTP response helpers",
    "nemochonk_moe_tc_kernels.cuh": "MoE TC kernels: fwht128, wide write/read norm, quantized dot, dense FFN",
    "nemochonk_pack_verify_io.cuh": "pack verify I/O: sha256, file reads, streamed range hash",
    "nemochonk_pack_verify_schema.cuh": "JSON parser/values, zstd section0, part validation",
    "nemochonk_pack_verify_report.cuh": "PackAuditReport json/human summary, NemoChonkPackVerifier::verify_file",
    "nemochonk_prefix_cache_pages.cuh": "xxh64 helpers, COW KV page alloc/write, page envelopes",
    "nemochonk_prefix_cache_layers.cuh": "CowDsaLayerCache: init/reset/materialize/append",
    "nemochonk_spec_draft_head.cuh": "DynamicDraftScreeningHead: init, slots, inject",
    "nemochonk_spec_rollback.cuh": "GdpStateRingRollbackManager and target probs",
    "nemochonk_spec_dmpt5.cuh": "AdaptiveBatchDraftPolicy, Dmtp5ConditionalGraphDrafter",
    "nemochonk_suffix_automaton.cuh": "SuffixAutomatonDrafter: transitions, configure",
    "nemochonk_tekken_config.cuh": "tekken config/base64/fnv helpers, ParsedConfig",
    "nemochonk_tekken_unicode.cuh": "UTF-8 decode, unicode classify (ws/letter) tables",
    "nemochonk_tekken_bpe.cuh": "TekkenTokenizer tables/special ids/trie/BPE encode",
    "nemochonk_tier1_kernels.cuh": "tier1 kernels: fwht128 warp, DSA stage1/2, blackwell/mxfp4 TC gemms",
    "nemochonk_tier1_dequant.cuh": "tier1 dequant: sk/e8p unpack, matrix row dequant, fused expert tile",
    "nemochonk_tier1_bucketed_moe.cuh": "BucketedMoeWorkspace, BucketedShortcutMoE forward",
    "nemochonk_tier1_dsa_indexer.cuh": "TwoStageDsaIndexer: pages, tokens, append",
    "nemochonk_tier_store_util.cuh": "tier store utils: locked buffers, profile records, KV pool tokens",
    "nemochonk_tier_store_slots.cuh": "AdaptiveExpertTierStore slot copies and location/heat resolution",
    "nemochonk_tier_store_evict.cuh": "tier store eviction, lookahead, KV elastic grow/shrink, host KV ring",
}


def main():
    root = pathlib.Path(sys.argv[1])
    apply = "--apply" in sys.argv[2:]
    seen = set()
    missed = []
    for f in sorted(root.rglob("*.cuh")):
        text = f.read_bytes().decode("utf-8")
        i = text.find("\n")
        first = text[:i + 1].rstrip("\r\n")
        m = HDR.match(first)
        if not m:
            continue
        feat, name, num, stem = m.groups()
        if name not in D:
            missed.append(name)
            continue
        seen.add(name)
        nl = "\r\n" if text[:i + 1].endswith("\r\n") else "\n"
        new_first = "// %s: %s - part %s of the %s split. %s%s" % (feat, name, num, stem, D[name], nl)
        if apply:
            f.write_bytes((new_first + text[i + 1:]).encode("utf-8"))
    print("described %d, in-table-unused %d, parts-without-description %s" %
          (len(seen), len(set(D) - seen), sorted(missed)[:5]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
