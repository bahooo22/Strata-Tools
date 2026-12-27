#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""W16 UPSTREAM-MERGE-2: port the upstream 715c2c3b1..b931c3063 hunks of the split monoliths into our part
files (nemochonk ncx/nc_kernels/nc_unit_test, kernels/cuda iq_kernels.cu + i8_expert.cuh).
Every replacement asserts exactly one match (CRLF-aware)."""
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else r"C:/Projects/Strata-3060Ti/tmp/wt-w13-up-1223/engine/src")


def patch(rel, pairs):
    p = ROOT / rel
    raw = p.read_bytes()
    crlf = raw.count(b"\r\n") > raw.count(b"\n") // 2
    t = raw.decode("utf-8")
    nl = "\r\n" if crlf else "\n"
    for a, b in pairs:
        a = a.replace("\r\n", "\n").replace("\n", nl)
        b = b.replace("\r\n", "\n").replace("\n", nl)
        c = t.count(a)
        if c != 1:
            raise SystemExit("%s: %d matches for %r" % (rel, c, a[:90]))
        t = t.replace(a, b)
    p.write_bytes(t.encode("utf-8"))
    print("patched", rel, "crlf" if crlf else "lf")


# ---- kernels/cuda/iq/i8_expert_base.cuh : comment line (upstream i8_expert.cuh 1-line change)
patch("kernels/cuda/iq/i8_expert_base.cuh", [(
    "// (12: Q4_K down of Ornith-1.5-35B Q4_K_M (20 of 41 layers) and of Qwen4-35B-A3B UD-IQ4_XS / UD-IQ4_NL, in a q4_lite build behind q4_opt_lossy();",
    "// (12: Q4_K down of Ornith-1.5-35B Q4_K_M (20 of 41 layers) and of Qwen4-35B-A3B UD-IQ4_XS / UD-IQ4_NL, in a q4_lite build behind q4_opt_lossy() or on gfx1030 / 1031 / 1032;",
)])

# ---- kernels/cuda/iq/iq_kernels.cu : HIP branch of native_expert_i8_supported (upstream iq_kernels.cu 3-line hunk)
patch("kernels/cuda/iq/iq_kernels.cu", [(
"""    static const bool explicit_q4_opt = std::getenv("STRATA_Q4_OPT") != nullptr;
    // (q4_opt_lossy: q4_opt_enabled() but not under STRATA_HALO_Q4_EXACT=1 on the Strix Halo)
    const bool q4_d12_ok = strata::core::q4_opt_lossy() && (!strata::core::rdna23_exact() || explicit_q4_opt);
""",
"""    static const char* const q4_opt_env = std::getenv("STRATA_Q4_OPT");   // q4_opt_lossy: q4_opt_enabled() but not under STRATA_HALO_Q4_EXACT=1 on the Strix Halo; gfx1030 / 1031 / 1032 need only no "0" and no EXACT switch (#9647)
    const bool q4_d12_ok = (strata::core::q4_opt_lossy() && (!strata::core::rdna23_exact() || q4_opt_env != nullptr)) || (L.d_type == 12 && !(q4_opt_env != nullptr && q4_opt_env[0] == '0') &&
                           !strata::core::rdna23_exact() && !strata::core::q4_arch_exact() && gfx_arch_is_gfx103x_i8(i8_device_gcn()));
""")])

# ---- nemochonk/kernels/kernels.cu : Pascal fallbacks (upstream nc_kernels.cu two hunks)
patch("nemochonk/kernels/kernels.cu", [
(
"""__device__ __forceinline__ void nc_st_release_sys_u32(uint32_t* ptr, uint32_t val) {
#if !defined(__HIP_PLATFORM_AMD__) && defined(__CUDA_ARCH__) && (__CUDA_ARCH__ >= 700)
    asm volatile("st.release.sys.global.u32 [%0], %1;" :: "l"(ptr), "r"(val) : "memory");
#else
""",
"""__device__ __forceinline__ void nc_st_release_sys_u32(uint32_t* ptr, uint32_t val) {
#if !defined(__HIP_PLATFORM_AMD__) && defined(__CUDA_ARCH__) && (__CUDA_ARCH__ >= 700)
    asm volatile("st.release.sys.global.u32 [%0], %1;" :: "l"(ptr), "r"(val) : "memory");
#elif defined(__CUDA_ARCH__) && (__CUDA_ARCH__ < 700)
    // Pascal: Windows drivers refuse to load a sm_6x module that contains system-scope atomics (CUDA_ERROR_NOT_SUPPORTED)
    __threadfence_system();
    *reinterpret_cast<volatile uint32_t*>(ptr) = val;
    __threadfence_system();
#else
"""),
(
"""    if (threadIdx.x == 0) {
        __threadfence_system();
        int ticket = atomicAdd_system(d_blocks_finished, 1);
        is_last_block = (ticket == (int)gridDim.x - 1);
    }
""",
"""    if (threadIdx.x == 0) {
        __threadfence_system();
#if defined(__CUDA_ARCH__) && (__CUDA_ARCH__ < 700)
        int ticket = atomicAdd(d_blocks_finished, 1);  // device memory, one GPU: device scope is enough
#else
        int ticket = atomicAdd_system(d_blocks_finished, 1);
#endif
        is_last_block = (ticket == (int)gridDim.x - 1);
    }
"""),
])

# ---- nemochonk/ncx/ncx_kernels_gdp_topk.cuh : reserve_gdp_halo (upstream ncx_kernels.cu 2-line hunk)
patch("nemochonk/ncx/ncx_kernels_gdp_topk.cuh", [(
"""namespace ncx {

void launch_gdp_prefill_fused(""",
"""namespace ncx {

bool reserve_gdp_halo(int T) { return gdppp::reserve_gdp_halo(T); }

void launch_gdp_prefill_fused(""")])

# ---- nemochonk/ncx/ncx_main_engine_decl.cuh : Engine fields (upstream ncx_main.cu hunk 1)
patch("nemochonk/ncx/ncx_main_engine_decl.cuh", [(
"""    int32_t* d_amax_id = nullptr;
    float* d_amax_val = nullptr;
    void* d_cublas_ws = nullptr;
""",
"""    int32_t* d_amax_id = nullptr;
    float* d_amax_val = nullptr;
    cudaEvent_t ev_emb_done = nullptr;
    bool emb_inflight = false;
    void* d_cublas_ws = nullptr;
""")])

# ---- nemochonk/ncx/ncx_main_load.cuh : embed_rows async guard + ev_emb_done (upstream ncx_main.cu hunks 2,3)
patch("nemochonk/ncx/ncx_main_load.cuh", [
(
"""    void embed_rows(const int* ids, int T) {
        for (int t = 0; t < T; ++t) std::memcpy(h_emb_raw + (size_t)t * emb_row_bytes, emb_host.data() + (size_t)ids[t] * emb_row_bytes, emb_row_bytes);
        if (embed_t->code == ncx::C_BF16) {
            CK(cudaMemcpyAsync(d_emb, h_emb_raw, (size_t)T * emb_row_bytes, cudaMemcpyHostToDevice, st));
        } else {
            CK(cudaMemcpyAsync(d_emb_raw, h_emb_raw, (size_t)T * emb_row_bytes, cudaMemcpyHostToDevice, st));
            ncx::launch_decode_bf16(embed_t->code, d_emb_raw, T, H, embed_t->fwht, d_e8p, d_emb, st);
        }
""",
"""    void embed_rows(const int* ids, int T) {
        if (emb_inflight && ev_emb_done) { CK(cudaEventSynchronize(ev_emb_done)); emb_inflight = false; }
        for (int t = 0; t < T; ++t) std::memcpy(h_emb_raw + (size_t)t * emb_row_bytes, emb_host.data() + (size_t)ids[t] * emb_row_bytes, emb_row_bytes);
        if (embed_t->code == ncx::C_BF16) {
            CK(cudaMemcpyAsync(d_emb, h_emb_raw, (size_t)T * emb_row_bytes, cudaMemcpyHostToDevice, st));
            if (ev_emb_done) { CK(cudaEventRecord(ev_emb_done, st)); emb_inflight = true; }
        } else {
            CK(cudaMemcpyAsync(d_emb_raw, h_emb_raw, (size_t)T * emb_row_bytes, cudaMemcpyHostToDevice, st));
            if (ev_emb_done) { CK(cudaEventRecord(ev_emb_done, st)); emb_inflight = true; }
            ncx::launch_decode_bf16(embed_t->code, d_emb_raw, T, H, embed_t->fwht, d_e8p, d_emb, st);
        }
"""),
(
"""    CK(cudaEventCreateWithFlags(&ev_join, cudaEventDisableTiming));
    if (cublasCreate(&cb) != CUBLAS_STATUS_SUCCESS) { std::fprintf(stderr, "cublasCreate failed\\n"); return false; }
""",
"""    CK(cudaEventCreateWithFlags(&ev_join, cudaEventDisableTiming));
    CK(cudaEventCreateWithFlags(&ev_emb_done, cudaEventDisableTiming));
    if (cublasCreate(&cb) != CUBLAS_STATUS_SUCCESS) { std::fprintf(stderr, "cublasCreate failed\\n"); return false; }
"""),
])

# ---- nemochonk/ncx/ncx_main_experts_setup.cuh : reserve_gdp_halo call (upstream ncx_main.cu hunk 4)
patch("nemochonk/ncx/ncx_main_experts_setup.cuh", [(
"""    } else {
        gdp_wy_bytes = 0;
        d_gdp_wy = nullptr;
    }
    idx_scores_elems = (size_t)std::min(Tmax, idx_tile()) * (size_t)max_ctx;
""",
"""    } else {
        gdp_wy_bytes = 0;
        d_gdp_wy = nullptr;
    }
    if (!ncx::reserve_gdp_halo(std::max(Tmax, pp_max))) {
        std::fprintf(stderr, "ncx: gdp halo alloc failed\\n");
        std::abort();
    }
    idx_scores_elems = (size_t)std::min(Tmax, idx_tile()) * (size_t)max_ctx;
""")])

# ---- nemochonk/ncx/ncx_main_expert_tier.cuh : CPU calib on fast links (upstream ncx_main.cu hunk 5)
patch("nemochonk/ncx/ncx_main_expert_tier.cuh", [(
"""                if (!cpu_explicit) {
                    std::fprintf(stderr, "[ncx] pinned H2D probe: %.1f GB/s%s\\n", gbs, gbs >= 20.0 ? " -> CPU expert pool off (copy the slab instead)" : "");
                    if (gbs >= 20.0) thr = 0;
                    else cpu_admit = 2;
""",
"""                if (!cpu_explicit) {
                    const bool fast_link = gbs >= 20.0;
                    // #10876: calibrate CPU expert compute vs PCIe slab copy on fast AMD links (matching CUDA) instead
                    // of blindly disabling CPU experts at >= 20 GB/s; NCX_CPU_CALIB=0 restores the hard cutoff.
                    if (fast_link && !(std::getenv("NCX_CPU_CALIB") && std::atoi(std::getenv("NCX_CPU_CALIB")) == 0)) cpu_calib = true;
                    else if (fast_link) thr = 0;
                    else cpu_admit = 2;
                    std::fprintf(stderr, "[ncx] pinned H2D probe: %.1f GB/s%s\\n", gbs,
                                 cpu_calib ? " -> CPU experts to be timed against the copy path"
                                           : (fast_link ? " -> CPU expert pool off (copy the slab instead)" : ""));
""")])

# ---- nemochonk/tests : the two new upstream checks (unit_test_split_serve.cuh) + include (unit_test_core.cuh)
patch("nemochonk/tests/unit_test_core.cuh", [(
'#include "http/http.hpp"\n',
'#include "http/http.hpp"\n#include "ncx/ncx_gdp_halo_plan.hpp"\n',
)])
patch("nemochonk/tests/unit_test_split_serve.cuh", [
(
"""static bool test_decode_serve_path() {
""",
"""static bool test_http_image_route_11017() {
    constexpr int EOS = 2, INST = 3, INST_END = 4, THINK = 34, THINK_END = 35;
    bool ok = true;
    // reasoning_effort=none appends [THINK][/THINK] after [/INST], producing a valid split_pos < len.
    const std::vector<int> img_none = {1, INST, 100, 101, INST_END, THINK, THINK_END};
    const int sp = nc_prefix_split_pos(img_none.data(), (int)img_none.size(), 0, EOS, INST_END);
    ok &= (sp == 5);
    // Text-only request: reuses prefix and takes the split_pos checkpoint branch.
    ok &= nc_http_should_reuse_prefix(false);
    ok &= nc_http_should_split_prefix(false, sp, 0, (int)img_none.size());
    // Image request (#11017): must NOT reuse a text-only prefix and must NOT take the text-only split branch.
    ok &= !nc_http_should_reuse_prefix(true);
    ok &= !nc_http_should_split_prefix(true, sp, 0, (int)img_none.size());
    ok &= !nc_http_should_split_prefix(true, sp, 3, (int)img_none.size());
    std::printf("[%s] HTTP image routing on reasoning=none & cached prefix (#11017): %s\\n",
                ok ? "PASS/CHECK" : "FAIL", ok ? "OK" : "FAIL");
    return ok;
}

static bool test_gdp_halo_plan_11047() {
    bool ok = true;
    // Short prompts (6-8 tokens, T <= 256) route to dedicated fixed small halo buffer (never reallocated).
    ok &= ncx::gdppp::gdp_halo_use_small(6);
    ok &= ncx::gdppp::gdp_halo_use_small(8);
    ok &= ncx::gdppp::gdp_halo_use_small(256);
    ok &= !ncx::gdppp::gdp_halo_use_small(257);
    ok &= !ncx::gdppp::gdp_halo_use_small(4096);
    ok &= (ncx::gdppp::gdp_halo_small_elems() == (size_t)3 * 16896u);
    // Multi-tile halo floor is 16 tiles (4096 tokens) and grows cleanly past 4096.
    ok &= (ncx::gdppp::gdp_halo_target_cap(8) == (size_t)16 * 3 * 16896u);
    ok &= (ncx::gdppp::gdp_halo_target_cap(4096) == (size_t)16 * 3 * 16896u);
    ok &= (ncx::gdppp::gdp_halo_target_cap(4097) == (size_t)17 * 3 * 16896u);
    std::printf("[%s] GDP halo capture-safe sizing & small-tile isolation (#11047): %s\\n",
                ok ? "PASS/CHECK" : "FAIL", ok ? "OK" : "FAIL");
    return ok;
}

static bool test_decode_serve_path() {
"""),
(
"""    ok &= test_prefix_split_pos();
    ok &= test_decode_serve_path();
""",
"""    ok &= test_prefix_split_pos();
    ok &= test_http_image_route_11017();
    ok &= test_gdp_halo_plan_11047();
    ok &= test_decode_serve_path();
"""),
])
print("W16 NCX PORT OK")
