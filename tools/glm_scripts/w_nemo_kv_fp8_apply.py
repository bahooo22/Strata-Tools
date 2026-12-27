#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""STRATA_NEMO_KV_MIX: per-attention-layer KV format plan for the nemotron engine (the qwen4 mix grammar:
"fp8", "fp8@0-4,fp16@5").  E4M3 slots live in their own buffers (one byte per value + fp16 scale per
(position, kv head)); the rest keep the fp16 cache.  Applies the edits to internal.hpp, init.cu,
kernels_attn.cuh, fa.cuh, decode.cu, prefill_layers.cu in the given gpu dir.
Each replacement asserts exactly one match (CRLF-aware)."""
import sys
from pathlib import Path

GPU = Path(sys.argv[1] if len(sys.argv) > 1 else r"C:/Projects/Strata-3060Ti/tmp/wt-w13-up-1223/engine/src/nemotron/gpu")


def patch(name, pairs):
    p = GPU / name
    raw = p.read_bytes()
    crlf = raw.count(b"\r\n") > raw.count(b"\n") // 2
    t = raw.decode("utf-8")
    nl = "\r\n" if crlf else "\n"
    for a, b in pairs:
        a = a.replace("\r\n", "\n").replace("\n", nl)
        b = b.replace("\r\n", "\n").replace("\n", nl)
        c = t.count(a)
        if c != 1:
            raise SystemExit("%s: %d matches for %r" % (name, c, a[:90]))
        t = t.replace(a, b)
    p.write_bytes(t.encode("utf-8"))
    print("patched", name, "crlf" if crlf else "lf")


# ------------------------------------------------------------------ internal.hpp
patch("internal.hpp", [(
"""    __half* d_kc = nullptr;   // n_attn * max_ctx * kv_dim
    __half* d_vc = nullptr;
""",
"""    __half* d_kc = nullptr;   // n_attn * max_ctx * kv_dim
    __half* d_vc = nullptr;
    // STRATA_NEMO_KV_MIX (the qwen4 STRATA_Q4_KV_MIX grammar: "fp8", "fp8@0-4,fp16@5"): the fp8 attention slots
    // live in d_kc8/d_vc8 (E4M3, one byte per value) with a per (position, kv head) fp16 scale = fp16(amax/448);
    // the fp16 slots stay in d_kc/d_vc.  kv8_ord / kv16_ord map an attn_slot to its own pool index.
    std::vector<uint8_t> kv8_slot;
    std::vector<int> kv8_ord;
    std::vector<int> kv16_ord;
    int kv8_n = 0;
    int kv16_n = 0;
    uint8_t* d_kc8 = nullptr;
    uint8_t* d_vc8 = nullptr;
    __half* d_ksc = nullptr;
    __half* d_vsc = nullptr;
""")])

# ------------------------------------------------------------------ init.cu
patch("init.cu", [
(
"""        I.kv_bytes = (size_t)attn_slot * (size_t)I.kv_stride * sizeof(__half) * 2;
        cu(cudaMalloc((void**)&I.d_kc, I.kv_bytes / 2), "d_kc");
        cu(cudaMalloc((void**)&I.d_vc, I.kv_bytes / 2), "d_vc");
        mp("kv");
""",
"""        // STRATA_NEMO_KV_MIX: comma-separated "fmt[@a-b]" items, fmt = fp16 | fp8, applied in order (later items
        // win); an item without a range covers every attention layer (ordinals 0..attn_slot-1).  "fp8" alone is
        // the whole cache in E4M3 (the qwen4 fp8 mix).  A bad spec leaves the fp16 cache.
        I.kv8_slot.assign((size_t)attn_slot, 0);
        if (const char* km = std::getenv("STRATA_NEMO_KV_MIX")) {
            std::string s(km);
            for (size_t p = 0; p < s.size() && !s.empty();) {
                size_t q = s.find(',', p);
                if (q == std::string::npos) q = s.size();
                std::string item = s.substr(p, q - p);
                p = q + 1;
                while (!item.empty() && item.front() == ' ') item.erase(item.begin());
                const size_t at = item.find('@');
                const std::string name = at == std::string::npos ? item : item.substr(0, at);
                if (name != "fp16" && name != "fp8") {
                    err = "STRATA_NEMO_KV_MIX: bad format '" + name + "'";
                    return false;
                }
                int lo = 0, hi = attn_slot - 1;
                if (at != std::string::npos) {
                    const std::string rng = item.substr(at + 1);
                    const size_t dash = rng.find('-');
                    try {
                        lo = std::stoi(dash == std::string::npos ? rng : rng.substr(0, dash));
                        hi = dash == std::string::npos ? lo : std::stoi(rng.substr(dash + 1));
                    } catch (...) {
                        err = "STRATA_NEMO_KV_MIX: bad range '" + rng + "'";
                        return false;
                    }
                }
                if (lo < 0 || hi > attn_slot - 1 || lo > hi) {
                    err = "STRATA_NEMO_KV_MIX: range out of 0.." + std::to_string(attn_slot - 1);
                    return false;
                }
                for (int s2 = lo; s2 <= hi; ++s2) I.kv8_slot[(size_t)s2] = name == "fp8" ? 1 : 0;
            }
        }
        I.kv8_n = 0;
        I.kv16_n = 0;
        I.kv8_ord.assign((size_t)attn_slot, -1);
        I.kv16_ord.assign((size_t)attn_slot, -1);
        for (int s2 = 0; s2 < attn_slot; ++s2) {
            if (I.kv8_slot[(size_t)s2]) I.kv8_ord[(size_t)s2] = I.kv8_n++;
            else I.kv16_ord[(size_t)s2] = I.kv16_n++;
        }
        I.kv_bytes = (size_t)I.kv16_n * (size_t)I.kv_stride * sizeof(__half) * 2 + (size_t)I.kv8_n * (size_t)I.kv_stride * 2;
        if (I.kv16_n > 0) {
            cu(cudaMalloc((void**)&I.d_kc, (size_t)I.kv16_n * (size_t)I.kv_stride * sizeof(__half)), "d_kc");
            cu(cudaMalloc((void**)&I.d_vc, (size_t)I.kv16_n * (size_t)I.kv_stride * sizeof(__half)), "d_vc");
        }
        if (I.kv8_n > 0) {
            cu(cudaMalloc((void**)&I.d_kc8, (size_t)I.kv8_n * (size_t)I.kv_stride), "d_kc8");
            cu(cudaMalloc((void**)&I.d_vc8, (size_t)I.kv8_n * (size_t)I.kv_stride), "d_vc8");
            const size_t sc_bytes = (size_t)I.kv8_n * (size_t)max_ctx * (size_t)kvh0 * sizeof(__half);
            cu(cudaMalloc((void**)&I.d_ksc, sc_bytes), "d_ksc");
            cu(cudaMalloc((void**)&I.d_vsc, sc_bytes), "d_vsc");
            std::fprintf(stderr, "nemotron gpu: KV mix: %d fp8 + %d fp16 attention layers (kv %.1f MiB)\\n",
                         I.kv8_n, I.kv16_n, (double)I.kv_bytes / 1048576.0);
        }
        mp("kv");
"""),
(
"""        if (I.d_kc) cudaFree(I.d_kc);
        if (I.d_vc) cudaFree(I.d_vc);
""",
"""        if (I.d_kc) cudaFree(I.d_kc);
        if (I.d_vc) cudaFree(I.d_vc);
        if (I.d_kc8) cudaFree(I.d_kc8);
        if (I.d_vc8) cudaFree(I.d_vc8);
        if (I.d_ksc) cudaFree(I.d_ksc);
        if (I.d_vsc) cudaFree(I.d_vsc);
"""),
])

# ------------------------------------------------------------------ kernels_attn.cuh
patch("kernels_attn.cuh", [(
"""// batched: n tokens of kv_dim each -> one launch per layer instead of n
__global__ void k_kv_store_b(const float* k, const float* v, __half* kc, __half* vc, int kv_dim, int n) {
    const size_t idx = (size_t)blockIdx.x * blockDim.x + threadIdx.x;
    const size_t total = (size_t)n * (size_t)kv_dim;
    if (idx >= total) return;
    kc[idx] = __float2half(k[idx]);
    vc[idx] = __float2half(v[idx]);
}
""",
"""// batched: n tokens of kv_dim each -> one launch per layer instead of n
__global__ void k_kv_store_b(const float* k, const float* v, __half* kc, __half* vc, int kv_dim, int n) {
    const size_t idx = (size_t)blockIdx.x * blockDim.x + threadIdx.x;
    const size_t total = (size_t)n * (size_t)kv_dim;
    if (idx >= total) return;
    kc[idx] = __float2half(k[idx]);
    vc[idx] = __float2half(v[idx]);
}

// E4M3 KV store (STRATA_NEMO_KV_MIX): each kv head's HD values get scale = fp16(amax / 448) and
// code = kv_fp8_from_f32(x / scale); the scale is rounded to fp16 first so the decode multiplies by it exactly.
__device__ __forceinline__ void kv8_quant(const float* k, const float* v, uint8_t* kc, uint8_t* vc, __half* ksc,
                                          __half* vsc, int idx, int d, int kvh, size_t sc_off, float* sh_k, float* sh_v,
                                          int nthreads) {
    sh_k[d] = fabsf(k[idx]);
    sh_v[d] = fabsf(v[idx]);
    __syncthreads();
    for (int off = nthreads >> 1; off > 0; off >>= 1) {
        if (d < off) {
            sh_k[d] = fmaxf(sh_k[d], sh_k[d + off]);
            sh_v[d] = fmaxf(sh_v[d], sh_v[d + off]);
        }
        __syncthreads();
    }
    const float ks = sh_k[0] > 0.0f ? sh_k[0] / strata::kernels::kKvFp8Max : 1.0f;
    const float vs = sh_v[0] > 0.0f ? sh_v[0] / strata::kernels::kKvFp8Max : 1.0f;
    const __half ksh = __float2half(ks);
    const __half vsh = __float2half(vs);
    const float ksf = __half2float(ksh);
    const float vsf = __half2float(vsh);
    kc[idx] = ksf > 0.0f ? strata::kernels::kv_fp8_from_f32(k[idx] / ksf) : 0;
    vc[idx] = vsf > 0.0f ? strata::kernels::kv_fp8_from_f32(v[idx] / vsf) : 0;
    if (d == 0) {
        ksc[sc_off + kvh] = ksh;
        vsc[sc_off + kvh] = vsh;
    }
}

// one token: grid = (kv heads), block = HD (128)
__global__ void k_kv_store8(const float* k, const float* v, uint8_t* kc, uint8_t* vc, __half* ksc, __half* vsc,
                            int HD) {
    const int kvh = blockIdx.x;
    const int d = threadIdx.x;
    __shared__ float sh_k[128], sh_v[128];
    kv8_quant(k, v, kc, vc, ksc, vsc, kvh * HD + d, d, kvh, 0, sh_k, sh_v, 128);
}

// batched: grid = (tokens, kv heads), block = HD (128); the scales are indexed [token][kv head]
__global__ void k_kv_store8_b(const float* k, const float* v, uint8_t* kc, uint8_t* vc, __half* ksc, __half* vsc,
                              int kv_dim, int HD) {
    const int i = blockIdx.x, kvh = blockIdx.y, d = threadIdx.x;
    __shared__ float sh_k[128], sh_v[128];
    kv8_quant(k, v, kc, vc, ksc, vsc, i * kv_dim + kvh * HD + d, d, kvh, (size_t)i * gridDim.y, sh_k, sh_v, 128);
}
"""),
(
"""__global__ void k_pack_kv(const __half* src, __half* dst, int kv_dim, int HKV, int HD, int P) {
    const int idx = blockIdx.x * blockDim.x + threadIdx.x;
    const int d = idx % HD;
    const int j = (idx / HD) % P;
    const int kvh = idx / (HD * P);
    if (kvh >= HKV) return;
    // the visible prefix starts at position 0, so the source is read from the first position
    dst[idx] = src[(size_t)j * (size_t)kv_dim + (size_t)kvh * (size_t)HD + (size_t)d];
}
""",
"""__global__ void k_pack_kv(const __half* src, __half* dst, int kv_dim, int HKV, int HD, int P) {
    const int idx = blockIdx.x * blockDim.x + threadIdx.x;
    const int d = idx % HD;
    const int j = (idx / HD) % P;
    const int kvh = idx / (HD * P);
    if (kvh >= HKV) return;
    // the visible prefix starts at position 0, so the source is read from the first position
    dst[idx] = src[(size_t)j * (size_t)kv_dim + (size_t)kvh * (size_t)HD + (size_t)d];
}

// STRATA_NEMO_KV_MIX: the same pack from the E4M3 cache, decoding with the per (position, kv head) fp16 scale
__global__ void k_pack_kv8(const uint8_t* src, const __half* sc, __half* dst, int kv_dim, int HKV, int HD, int P) {
    const int idx = blockIdx.x * blockDim.x + threadIdx.x;
    const int d = idx % HD;
    const int j = (idx / HD) % P;
    const int kvh = idx / (HD * P);
    if (kvh >= HKV) return;
    const uint8_t q = src[(size_t)j * (size_t)kv_dim + (size_t)kvh * (size_t)HD + (size_t)d];
    dst[idx] = __float2half(strata::kernels::kv_fp8_to_f32(q) * __half2float(sc[(size_t)j * (size_t)HKV + kvh]));
}
"""),
])

# ------------------------------------------------------------------ fa.cuh
patch("fa.cuh", [
(
"""    const __half* Q;            // q16
    const __half* K;            // k16 (head kvh at kvh * stride_kv_h)
    const __half* V;            // v16
""",
"""    const __half* Q;            // q16
    const __half* K;            // k16 (head kvh at kvh * stride_kv_h)
    const __half* V;            // v16
    // STRATA_NEMO_KV_MIX: E4M3 bytes + fp16 scale per (position, kv head); non-null K8 switches the decode load
    const uint8_t* K8 = nullptr;
    const uint8_t* V8 = nullptr;
    const __half* KSc = nullptr;
    const __half* VSc = nullptr;
"""),
(
"""            uint4 kv0 = make_uint4(0, 0, 0, 0);
            if (r < ncol)
                kv0 = __ldg(reinterpret_cast<const uint4*>(
                    a.K + (size_t) (c0 + r) * a.kv_row_stride + c8 + (size_t) kvh * a.kv_head_stride));
            *reinterpret_cast<uint4*>(&S.kv[r][c8]) = kv0;
""",
"""            uint4 kv0 = make_uint4(0, 0, 0, 0);
            if (r < ncol) {
                if (a.K8) {
                    const uint8_t* kp = a.K8 + (size_t) (c0 + r) * a.kv_row_stride + c8 + (size_t) kvh * a.kv_head_stride;
                    const float sc = __half2float(a.KSc[(size_t) (c0 + r) * (a.H / kG) + kvh]);
                    uint32_t w[4];
#pragma unroll
                    for (int e = 0; e < 4; ++e) {
                        const __half lo = __float2half(strata::kernels::kv_fp8_to_f32(kp[2 * e]) * sc);
                        const __half hi = __float2half(strata::kernels::kv_fp8_to_f32(kp[2 * e + 1]) * sc);
                        const __half2 h2 = __halves2half2(lo, hi);
                        w[e] = *reinterpret_cast<const uint32_t*>(&h2);
                    }
                    kv0 = make_uint4(w[0], w[1], w[2], w[3]);
                } else {
                    kv0 = __ldg(reinterpret_cast<const uint4*>(
                        a.K + (size_t) (c0 + r) * a.kv_row_stride + c8 + (size_t) kvh * a.kv_head_stride));
                }
            }
            *reinterpret_cast<uint4*>(&S.kv[r][c8]) = kv0;
"""),
(
"""            uint4 vv = make_uint4(0, 0, 0, 0);
            if (r < ncol)
                vv = __ldg(reinterpret_cast<const uint4*>(
                    a.V + (size_t) (c0 + r) * a.kv_row_stride + c8 + (size_t) kvh * a.kv_head_stride));
            *reinterpret_cast<uint4*>(&S.kv[r][c8]) = vv;
""",
"""            uint4 vv = make_uint4(0, 0, 0, 0);
            if (r < ncol) {
                if (a.V8) {
                    const uint8_t* vp = a.V8 + (size_t) (c0 + r) * a.kv_row_stride + c8 + (size_t) kvh * a.kv_head_stride;
                    const float sc = __half2float(a.VSc[(size_t) (c0 + r) * (a.H / kG) + kvh]);
                    uint32_t w[4];
#pragma unroll
                    for (int e = 0; e < 4; ++e) {
                        const __half lo = __float2half(strata::kernels::kv_fp8_to_f32(vp[2 * e]) * sc);
                        const __half hi = __float2half(strata::kernels::kv_fp8_to_f32(vp[2 * e + 1]) * sc);
                        const __half2 h2 = __halves2half2(lo, hi);
                        w[e] = *reinterpret_cast<const uint32_t*>(&h2);
                    }
                    vv = make_uint4(w[0], w[1], w[2], w[3]);
                } else {
                    vv = __ldg(reinterpret_cast<const uint4*>(
                        a.V + (size_t) (c0 + r) * a.kv_row_stride + c8 + (size_t) kvh * a.kv_head_stride));
                }
            }
            *reinterpret_cast<uint4*>(&S.kv[r][c8]) = vv;
"""),
(
"""                          float scale, Variant v = k4x32, unsigned long long* prof = nullptr,
                          int kv_row_stride = 0, int kv_head_stride = 0, int c_per = 0,
                          float* part_acc = nullptr, float* part_m = nullptr, float* part_l = nullptr) {
""",
"""                          float scale, Variant v = k4x32, unsigned long long* prof = nullptr,
                          int kv_row_stride = 0, int kv_head_stride = 0, int c_per = 0,
                          float* part_acc = nullptr, float* part_m = nullptr, float* part_l = nullptr,
                          const uint8_t* K8 = nullptr, const uint8_t* V8 = nullptr,
                          const __half* KSc = nullptr, const __half* VSc = nullptr) {
"""),
(
"""    a.Q = Q; a.K = K; a.V = V; a.O = O;
    a.T = T; a.P = P; a.p0 = p0; a.H = H; a.HD = HD;
""",
"""    a.Q = Q; a.K = K; a.V = V; a.O = O;
    a.K8 = K8; a.V8 = V8; a.KSc = KSc; a.VSc = VSc;
    a.T = T; a.P = P; a.p0 = p0; a.H = H; a.HD = HD;
"""),
])

# ------------------------------------------------------------------ decode.cu
patch("decode.cu", [
(
"""    const int64_t n_pos = pos + 1;
    __half* kc = d_kc + (size_t)L.attn_slot * (size_t)kv_stride;
    __half* vc = d_vc + (size_t)L.attn_slot * (size_t)kv_stride;
    __half* kc_pos = kc + (size_t)pos * (size_t)kvd;
    __half* vc_pos = vc + (size_t)pos * (size_t)kvd;

    mmvq_q1(L.aq, d_q);
    mmvq_q1(L.ak, d_k);
    mmvq_q1(L.av, d_v);
    k_kv_store<<<(unsigned int)((kvd + 255) / 256), 256, 0, st>>>(d_k, d_v, kc_pos, vc_pos, (int)kvd);
    const float kq_scale = 1.0f / std::sqrt((float)klen);
    if (std::getenv("STRATA_NEMOTRON_OLD_DEC") != nullptr) {
""",
"""    const int64_t n_pos = pos + 1;
    const int as = (int)L.attn_slot;
    const bool kv8 = kv8_slot[(size_t)as] != 0;
    const int ksl = kv8 ? kv8_ord[(size_t)as] : kv16_ord[(size_t)as];
    __half* kc = kv8 ? nullptr : d_kc + (size_t)ksl * (size_t)kv_stride;
    __half* vc = kv8 ? nullptr : d_vc + (size_t)ksl * (size_t)kv_stride;
    __half* kc_pos = kv8 ? nullptr : kc + (size_t)pos * (size_t)kvd;
    __half* vc_pos = kv8 ? nullptr : vc + (size_t)pos * (size_t)kvd;
    uint8_t* kc8 = kv8 ? d_kc8 + (size_t)ksl * (size_t)kv_stride : nullptr;
    uint8_t* vc8 = kv8 ? d_vc8 + (size_t)ksl * (size_t)kv_stride : nullptr;
    __half* ksc = kv8 ? d_ksc + (size_t)ksl * (size_t)max_ctx * (size_t)kvh : nullptr;
    __half* vsc = kv8 ? d_vsc + (size_t)ksl * (size_t)max_ctx * (size_t)kvh : nullptr;

    mmvq_q1(L.aq, d_q);
    mmvq_q1(L.ak, d_k);
    mmvq_q1(L.av, d_v);
    if (kv8) {
        k_kv_store8<<<(unsigned)kvh, 128, 0, st>>>(d_k, d_v, kc8 + (size_t)pos * (size_t)kvd, vc8 + (size_t)pos * (size_t)kvd,
                                                   ksc + (size_t)pos * (size_t)kvh, vsc + (size_t)pos * (size_t)kvh,
                                                   (int)klen);
    } else {
        k_kv_store<<<(unsigned int)((kvd + 255) / 256), 256, 0, st>>>(d_k, d_v, kc_pos, vc_pos, (int)kvd);
    }
    const float kq_scale = 1.0f / std::sqrt((float)klen);
    if (!kv8 && std::getenv("STRATA_NEMOTRON_OLD_DEC") != nullptr) {
"""),
(
"""            fa_dec = nemofa::nemofa_launch(dim3((unsigned)dec_split, (unsigned)kvh), dim3(64), st, d_qh, kc, vc, d_attn, 1,
                                           (int)n_pos, (int)pos, (int)n_head, (int)kvh, (int)klen, (int)max_ctx, kq_scale,
                                           nemofa::k1x64, nullptr, (int)kvd, (int)klen, per, d_dec_acc, d_dec_m, d_dec_l);
        }
        if (!fa_dec) {
            k_decode_attn_split<<<dim3((unsigned)dec_split, (unsigned)kvh), 256, 0, st>>>(d_q, kc, vc, (int)kvd, (int)n_pos,
""",
"""            fa_dec = nemofa::nemofa_launch(dim3((unsigned)dec_split, (unsigned)kvh), dim3(64), st, d_qh, kc, vc, d_attn, 1,
                                           (int)n_pos, (int)pos, (int)n_head, (int)kvh, (int)klen, (int)max_ctx, kq_scale,
                                           nemofa::k1x64, nullptr, (int)kvd, (int)klen, per, d_dec_acc, d_dec_m, d_dec_l,
                                           kc8, vc8, ksc, vsc);
        }
        if (!fa_dec && kv8) throw std::runtime_error("nemotron gpu: KV fp8 needs the flash-attention decode path");
        if (!fa_dec) {
            k_decode_attn_split<<<dim3((unsigned)dec_split, (unsigned)kvh), 256, 0, st>>>(d_q, kc, vc, (int)kvd, (int)n_pos,
"""),
])

# ------------------------------------------------------------------ prefill_layers.cu
patch("prefill_layers.cu", [
(
"""    __half* kc = d_kc + (size_t)L.attn_slot * (size_t)kv_stride;
    __half* vc = d_vc + (size_t)L.attn_slot * (size_t)kv_stride;
""",
"""    const int as = (int)L.attn_slot;
    const bool kv8 = kv8_slot[(size_t)as] != 0;
    const int ksl = kv8 ? kv8_ord[(size_t)as] : kv16_ord[(size_t)as];
    __half* kc = kv8 ? nullptr : d_kc + (size_t)ksl * (size_t)kv_stride;
    __half* vc = kv8 ? nullptr : d_vc + (size_t)ksl * (size_t)kv_stride;
    uint8_t* kc8 = kv8 ? d_kc8 + (size_t)ksl * (size_t)kv_stride : nullptr;
    uint8_t* vc8 = kv8 ? d_vc8 + (size_t)ksl * (size_t)kv_stride : nullptr;
    __half* ksc = kv8 ? d_ksc + (size_t)ksl * (size_t)max_ctx * (size_t)kvh : nullptr;
    __half* vsc = kv8 ? d_vsc + (size_t)ksl * (size_t)max_ctx * (size_t)kvh : nullptr;
"""),
(
"""    {
        const size_t total = (size_t)n * (size_t)kvd;
        k_kv_store_b<<<(unsigned)((total + 255) / 256), 256, 0, st>>>(d_kb, d_vb, kc + (size_t)pos * (size_t)kvd,
                                                                      vc + (size_t)pos * (size_t)kvd, (int)kvd, n);
    }
""",
"""    if (kv8) {
        k_kv_store8_b<<<dim3((unsigned)n, (unsigned)kvh), 128, 0, st>>>(d_kb, d_vb, kc8 + (size_t)pos * (size_t)kvd,
                                                                        vc8 + (size_t)pos * (size_t)kvd,
                                                                        ksc + (size_t)pos * (size_t)kvh,
                                                                        vsc + (size_t)pos * (size_t)kvh, (int)kvd, (int)klen);
    } else {
        const size_t total = (size_t)n * (size_t)kvd;
        k_kv_store_b<<<(unsigned)((total + 255) / 256), 256, 0, st>>>(d_kb, d_vb, kc + (size_t)pos * (size_t)kvd,
                                                                      vc + (size_t)pos * (size_t)kvd, (int)kvd, n);
    }
"""),
(
"""        if (fa_on) {
            k_pack_kv<<<pg, 256, 0, st>>>(kc, d_kpack, (int)kvd, (int)kvh, (int)klen, P);
            k_pack_kv<<<pg, 256, 0, st>>>(vc, d_vpack, (int)kvd, (int)kvh, (int)vlen, P);
            k_f32_to_f16<<<(unsigned)((qelems + 255) / 256), 256, 0, st>>>(d_qb, d_qh, qelems);
        }
""",
"""        if (fa_on) {
            if (kv8) {
                k_pack_kv8<<<pg, 256, 0, st>>>(kc8, ksc, d_kpack, (int)kvd, (int)kvh, (int)klen, P);
                k_pack_kv8<<<pg, 256, 0, st>>>(vc8, vsc, d_vpack, (int)kvd, (int)kvh, (int)vlen, P);
            } else {
                k_pack_kv<<<pg, 256, 0, st>>>(kc, d_kpack, (int)kvd, (int)kvh, (int)klen, P);
                k_pack_kv<<<pg, 256, 0, st>>>(vc, d_vpack, (int)kvd, (int)kvh, (int)vlen, P);
            }
            k_f32_to_f16<<<(unsigned)((qelems + 255) / 256), 256, 0, st>>>(d_qb, d_qh, qelems);
        }
"""),
(
"""        if (!ok) {
            // the kernel could not serve this geometry: the per-token path stays as the fallback
            for (int i = 0; i < n; ++i) {
""",
"""        if (!ok && kv8) throw std::runtime_error("nemotron gpu: KV fp8 needs the flash-attention prefill path");
        if (!ok) {
            // the kernel could not serve this geometry: the per-token path stays as the fallback
            for (int i = 0; i < n; ++i) {
"""),
])
print("ALL OK")
