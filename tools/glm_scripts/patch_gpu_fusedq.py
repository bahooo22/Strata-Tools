import io
p = "C:/Projects/Strata-3060Ti/tmp/wt-nemotron-1217/engine/src/nemotron/nemotron_gpu.cu"
s = io.open(p, encoding="utf-8").read()


def rep(old, new, cnt=1):
    global s
    c = s.count(old)
    assert c == cnt, (c, cnt, old[:90])
    s = s.replace(old, new)


# include q8_1_finite with the fast-math division of native_mmvq.cu (bit-for-bit q8_1 blocks)
rep('#include "strata/kernels/native_mmvq.hpp"',
    '#define STRATA_Q81_FASTMATH_DIV 1\n#include "strata/kernels/q8_1_finite.hpp"\n#include "strata/kernels/native_mmvq.hpp"')

# fused kernel after k_relu_sqr
rep("""__global__ void k_relu_sqr(float* x, int n) {
    const int i = threadIdx.x + blockIdx.x * blockDim.x;
    if (i < n) {
        const float v = x[i];
        x[i] = v > 0.0f ? v * v : 0.0f;
    }
}""",
"""__global__ void k_relu_sqr(float* x, int n) {
    const int i = threadIdx.x + blockIdx.x * blockDim.x;
    if (i < n) {
        const float v = x[i];
        x[i] = v > 0.0f ? v * v : 0.0f;
    }
}

// Fused relu(x)^2 -> q8_1 (the same block layout and arithmetic as native_quantize_q8_1_kernel: one warp per
// 32-element block, warp max/sum via xor shfl, q8_1_finite/q8_1_quant/q8_1_ds; n must be a multiple of 32).
struct NemQ81 {
    __half2 ds;
    int8_t qs[32];
};
__device__ __forceinline__ float d_warp_sum(float x) {
#pragma unroll
    for (int off = 16; off > 0; off >>= 1) x += __shfl_xor_sync(0xffffffffu, x, off, 32);
    return x;
}
__device__ __forceinline__ float d_warp_max(float x) {
#pragma unroll
    for (int off = 16; off > 0; off >>= 1) x = fmaxf(x, __shfl_xor_sync(0xffffffffu, x, off, 32));
    return x;
}
__launch_bounds__(256, 1)
__global__ void k_relu_sqr_quantize_q8_1(const float* x_, NemQ81* y_, int n) {
    const int i = int(blockIdx.x) * 256 + int(threadIdx.x);
    if (i >= n) return;
    const float x0 = x_[i];
    const float xi = x0 > 0.0f ? x0 * x0 : 0.0f;
    const float amax = d_warp_max(fabsf(xi));
    const float sum = d_warp_sum(xi);
    const float d = strata::kernels::q8_1_finite(amax / 127.0f);
    const int8_t q = strata::kernels::q8_1_quant(xi, d, amax);
    y_[i >> 5].qs[i & 31] = q;
    if ((i & 31) == 0) y_[i >> 5].ds = strata::kernels::q8_1_ds(d, sum);
}""")

# moe() single: expert pair
rep("""        strata::kernels::native_mmvq((int)lw.ffn_up_exps->type, slot, d_xq, d_ff, (int)e, (int)ff, 1, st);
        k_relu_sqr<<<(unsigned)((ff + 255) / 256), 256, 0, st>>>(d_ff, (int)ff);
        strata::kernels::native_quantize_q8_1(d_ff, d_xq2, (int)ff, 1, st);
        strata::kernels::native_mmvq((int)lw.ffn_down_exps->type, dn_ptr, d_xq2, d_moe_out + (size_t)i * (size_t)e,
                                     (int)ff, (int)e, 1, st);""",
"""        strata::kernels::native_mmvq((int)lw.ffn_up_exps->type, slot, d_xq, d_ff, (int)e, (int)ff, 1, st);
        k_relu_sqr_quantize_q8_1<<<(unsigned)((ff + 255) / 256), 256, 0, st>>>(d_ff, reinterpret_cast<NemQ81*>(d_xq2), (int)ff);
        strata::kernels::native_mmvq((int)lw.ffn_down_exps->type, dn_ptr, d_xq2, d_moe_out + (size_t)i * (size_t)e,
                                     (int)ff, (int)e, 1, st);""")

# moe() single: shared pair
rep("""    strata::kernels::native_mmvq(L.up_shexp.type, L.up_shexp.w, d_xq, d_ff, (int)e, (int)sff, 1, st);
    k_relu_sqr<<<(unsigned)((sff + 255) / 256), 256, 0, st>>>(d_ff, (int)sff);
    strata::kernels::native_quantize_q8_1(d_ff, d_xq2, (int)sff, 1, st);
    strata::kernels::native_mmvq(L.down_shexp.type, L.down_shexp.w, d_xq2, d_moe_out + (size_t)used * (size_t)e,
                                 (int)sff, (int)e, 1, st);""",
"""    strata::kernels::native_mmvq(L.up_shexp.type, L.up_shexp.w, d_xq, d_ff, (int)e, (int)sff, 1, st);
    k_relu_sqr_quantize_q8_1<<<(unsigned)((sff + 255) / 256), 256, 0, st>>>(d_ff, reinterpret_cast<NemQ81*>(d_xq2), (int)sff);
    strata::kernels::native_mmvq(L.down_shexp.type, L.down_shexp.w, d_xq2, d_moe_out + (size_t)used * (size_t)e,
                                 (int)sff, (int)e, 1, st);""")

# moe_batch: expert pair
rep("""            strata::kernels::native_mmvq((int)lw.ffn_up_exps->type, slot, xcol, d_ff, (int)e, (int)ff, 1, st);
            k_relu_sqr<<<(unsigned)((ff + 255) / 256), 256, 0, st>>>(d_ff, (int)ff);
            strata::kernels::native_quantize_q8_1(d_ff, d_xq2, (int)ff, 1, st);
            strata::kernels::native_mmvq((int)lw.ffn_down_exps->type, dn_ptr, d_xq2,
                                         d_moeb + ((size_t)i * (size_t)used + (size_t)j) * (size_t)e, (int)ff, (int)e, 1, st);""",
"""            strata::kernels::native_mmvq((int)lw.ffn_up_exps->type, slot, xcol, d_ff, (int)e, (int)ff, 1, st);
            k_relu_sqr_quantize_q8_1<<<(unsigned)((ff + 255) / 256), 256, 0, st>>>(d_ff, reinterpret_cast<NemQ81*>(d_xq2), (int)ff);
            strata::kernels::native_mmvq((int)lw.ffn_down_exps->type, dn_ptr, d_xq2,
                                         d_moeb + ((size_t)i * (size_t)used + (size_t)j) * (size_t)e, (int)ff, (int)e, 1, st);""")

# moe_batch: shared pair over n tokens
rep("""    strata::kernels::native_mmvq(L.up_shexp.type, L.up_shexp.w, d_xqb, d_ffb, (int)e, (int)sff, n, st);
    k_relu_sqr<<<(unsigned)((n * sff + 255) / 256), 256, 0, st>>>(d_ffb, (int)(n * sff));
    strata::kernels::native_quantize_q8_1(d_ffb, d_xq2b, (int)sff, n, st);
    strata::kernels::native_mmvq(L.down_shexp.type, L.down_shexp.w, d_xq2b, d_moesb, (int)sff, (int)e, n, st);""",
"""    strata::kernels::native_mmvq(L.up_shexp.type, L.up_shexp.w, d_xqb, d_ffb, (int)e, (int)sff, n, st);
    k_relu_sqr_quantize_q8_1<<<(unsigned)((n * sff + 255) / 256), 256, 0, st>>>(d_ffb, reinterpret_cast<NemQ81*>(d_xq2b),
                                                                               (int)(n * sff));
    strata::kernels::native_mmvq(L.down_shexp.type, L.down_shexp.w, d_xq2b, d_moesb, (int)sff, (int)e, n, st);""")

io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("fused relu_sqr+quantize patched")
