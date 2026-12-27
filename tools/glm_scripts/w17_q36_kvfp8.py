#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""W17 Q35-PORT: add KV_FP8 (E4M3, 34-byte block like q8_0) to the qwen35moe engine (q36_engine.cu) —
the qwen4 STRATA_Q4_KV_MIX / nemotron STRATA_NEMO_KV_MIX improvement ported to KAT-Coder (strata-q36.exe)."""
import sys
from pathlib import Path

P = Path(sys.argv[1] if len(sys.argv) > 1 else r"C:/Projects/Strata-3060Ti/tmp/wt-w13-up-1223/engine/src/qwen35/q36_engine.cu")
raw = P.read_bytes()
crlf = raw.count(b"\r\n") > raw.count(b"\n") // 2
t = raw.decode("utf-8")
nl = "\r\n" if crlf else "\n"


def rep(a, b):
    global t
    a = a.replace("\n", nl)
    b = b.replace("\n", nl)
    c = t.count(a)
    if c != 1:
        raise SystemExit("%d matches for %r" % (c, a[:80]))
    t = t.replace(a, b)


rep('#include "strata/kernels/native_mmvq.hpp"\n',
    '#include "strata/kernels/native_mmvq.hpp"\n#include "strata/kernels/kv_fp8.hpp"\n')

rep("enum KvType { KV_F32 = 0, KV_Q8 = 8, KV_Q4 = 4, KV_Q5 = 5, KV_Q51 = 51 };",
    "enum KvType { KV_F32 = 0, KV_Q8 = 8, KV_Q4 = 4, KV_Q5 = 5, KV_Q51 = 51, KV_FP8 = 58 };   // KV_FP8: E4M3 codes (kv_fp8.hpp), 34-byte block like q8_0")

rep("""    case KV_Q8: return 34;
    case KV_Q4: return 18;
""",
"""    case KV_Q8: return 34;
    case KV_FP8: return 34;
    case KV_Q4: return 18;
""")

rep("""    case KV_Q8: return 16;                  // 8 x fp16 d
    case KV_Q4: return 16;                  // 8 x fp16 d
""",
"""    case KV_Q8: return 16;                  // 8 x fp16 d
    case KV_FP8: return 16;                 // 8 x fp16 d
    case KV_Q4: return 16;                  // 8 x fp16 d
""")

rep("""    case KV_Q8: return 32;
    case KV_Q4: return 16;
""",
"""    case KV_Q8: return 32;
    case KV_FP8: return 32;
    case KV_Q4: return 16;
""")

rep("""template <> __device__ inline void kv_store<KV_Q4>(uint8_t* row, int blk, int i, float v) {
""",
"""template <> __device__ inline void kv_store<KV_FP8>(uint8_t* row, int blk, int i, float v) {
    const int lane = i & 31;
    const float amax = warp_max_all(fabsf(v));
    const __half dh = __float2half(amax > 0.f ? amax / strata::kernels::kKvFp8Max : 0.f);
    if (lane == 0) ((__half*) row)[blk] = dh;
    const float d = __half2float(dh);
    kv_code_ptr(row, KV_FP8, blk)[lane] = d > 0.f ? strata::kernels::kv_fp8_from_f32(v / d) : (uint8_t) 0;
}
template <> __device__ inline void kv_store<KV_Q4>(uint8_t* row, int blk, int i, float v) {
""")

rep("""template <> __device__ inline float kv_load<KV_Q4>(const uint8_t* row, int blk, int i) {
""",
"""template <> __device__ inline float kv_load<KV_FP8>(const uint8_t* row, int blk, int i) {
    return strata::kernels::kv_fp8_to_f32(kv_code_ptr(row, KV_FP8, blk)[i]) * __half2float(((__half*) row)[blk]);
}
template <> __device__ inline float kv_load<KV_Q4>(const uint8_t* row, int blk, int i) {
""")

rep("""            case KV_Q8:
                kv_store<KV_Q8>(krow, blk, i, v);
                kv_store<KV_Q8>(vrow, blk, i, vv);
                break;
""",
"""            case KV_Q8:
                kv_store<KV_Q8>(krow, blk, i, v);
                kv_store<KV_Q8>(vrow, blk, i, vv);
                break;
            case KV_FP8:
                kv_store<KV_FP8>(krow, blk, i, v);
                kv_store<KV_FP8>(vrow, blk, i, vv);
                break;
""")

rep("            case KV_Q8: a = kv_dot<KV_Q8>(qs, rowk, HD); break;\n",
    "            case KV_Q8: a = kv_dot<KV_Q8>(qs, rowk, HD); break;\n            case KV_FP8: a = kv_dot<KV_FP8>(qs, rowk, HD); break;\n")

rep("        case KV_Q8: acc = kv_vec<KV_Q8>(rowv, j, sc, n); break;\n",
    "        case KV_Q8: acc = kv_vec<KV_Q8>(rowv, j, sc, n); break;\n        case KV_FP8: acc = kv_vec<KV_FP8>(rowv, j, sc, n); break;\n")

rep("""                    case KV_Q8:
                        k_kv_f16_kv<KV_Q8><<<grid1(nkv), kThreads, 0, st>>>(kq[li], vq[li], k16, v16, ctx, P, HD, HKV);
                        break;
""",
"""                    case KV_Q8:
                        k_kv_f16_kv<KV_Q8><<<grid1(nkv), kThreads, 0, st>>>(kq[li], vq[li], k16, v16, ctx, P, HD, HKV);
                        break;
                    case KV_FP8:
                        k_kv_f16_kv<KV_FP8><<<grid1(nkv), kThreads, 0, st>>>(kq[li], vq[li], k16, v16, ctx, P, HD, HKV);
                        break;
""")

rep("""        if (v == "q8_0" || v == "q8" || v == "int8") return KV_Q8;
""",
"""        if (v == "q8_0" || v == "q8" || v == "int8") return KV_Q8;
        if (v == "fp8" || v == "fp8_e4m3" || v == "e4m3") return KV_FP8;
""")

rep('std::fprintf(stderr, "strata-q36: --kv-type takes fp32, q8_0, q5_1, q5_0 or q4_0\\n");',
    'std::fprintf(stderr, "strata-q36: --kv-type takes fp32, q8_0, q5_1, q5_0, q4_0 or fp8\\n");')

P.write_bytes(t.encode("utf-8"))
print("q36 KV_FP8 patched", "crlf" if crlf else "lf")
