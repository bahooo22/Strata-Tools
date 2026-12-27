import io
p = "C:/Projects/Strata-3060Ti/tmp/wt-nemotron-1217/engine/src/nemotron/nemotron_gpu.cu"
s = io.open(p, encoding="utf-8").read()


def rep(old, new, cnt=1):
    global s
    c = s.count(old)
    assert c == cnt, (c, cnt, old[:90])
    s = s.replace(old, new)


# 1) batched mamba kernels after k_mamba_norm
rep("""__global__ void k_mamba_norm(const float* proj, const float* yraw, const float* nw, float* out, int gs, float eps) {""",
"""// batched Mamba-2: one call per layer over n tokens — conv walks the tokens inside the block (state is sequential),
// the scan keeps one block per head and loops over tokens, the norm is one block per (group, token).
__global__ void k_mamba_conv_b(const float* projb, const float* cw, const float* cb, float* state, float* xbcb, int n_tok,
                               int d_inner, int conv_dim, int d_conv, int d_in_proj) {
    const int c = blockIdx.x * blockDim.x + threadIdx.x;
    if (c >= conv_dim) return;
    for (int t = 0; t < n_tok; ++t) {
        const float* proj = projb + (size_t)t * d_in_proj;
        float acc = cb[c];
        for (int k = 0; k < d_conv - 1; ++k) acc += state[k * conv_dim + c] * cw[c * d_conv + k];
        const float cur = proj[d_inner + c];
        acc += cur * cw[c * d_conv + (d_conv - 1)];
        for (int k = 0; k + 1 < d_conv - 1; ++k) state[k * conv_dim + c] = state[(k + 1) * conv_dim + c];
        state[(d_conv - 2) * conv_dim + c] = cur;
        xbcb[(size_t)t * conv_dim + c] = d_silu(acc);
    }
}

__global__ void k_mamba_scan_b(const float* projb, const float* xbcb, const float* dt_b, const float* A, const float* D,
                               float* ss, float* yrawb, int n_tok, int n_head, int head_dim, int d_state, int n_group,
                               int dt_off, int b_base, int c_base, int d_in_proj, int conv_dim) {
    const int h = blockIdx.x;
    const int d = threadIdx.x;
    if (d >= head_dim) return;
    const int grp = h / (n_head / n_group);
    const int i = h * head_dim + d;
    float* row = ss + (size_t)i * d_state;
    for (int t = 0; t < n_tok; ++t) {
        const float* proj = projb + (size_t)t * d_in_proj;
        const float* xbc = xbcb + (size_t)t * conv_dim;
        const float dt = proj[dt_off + h] + dt_b[h];
        const float dt_sp = dt > 20.0f ? dt : log1pf(__expf(dt));
        const float dA = __expf(dt_sp * A[h]);
        const float* B = xbc + b_base + grp * d_state;
        const float* C = xbc + c_base + grp * d_state;
        const float x = xbc[i];
        const float xd = x * dt_sp;
        float sum = 0.0f;
        for (int s = 0; s < d_state; ++s) {
            const float v = row[s] * dA + xd * B[s];
            row[s] = v;
            sum += v * C[s];
        }
        yrawb[(size_t)t * (n_head * head_dim) + i] = sum + x * D[h];
    }
}

__global__ void k_mamba_norm_b(const float* projb, const float* yrawb, const float* nw, float* outb, int n_tok,
                               int d_inner, int gs, float eps, int d_in_proj) {
    const int grp = blockIdx.x;
    const int row = blockIdx.y;
    const int j = threadIdx.x;
    const int i = grp * gs + j;
    const float v = d_silu(projb[(size_t)row * d_in_proj + i]) * yrawb[(size_t)row * d_inner + i];
    __shared__ float red[1024];
    red[j] = v * v;
    __syncthreads();
    for (int off = (gs >> 1); off > 0; off >>= 1) {
        if (j < off) red[j] += red[j + off];
        __syncthreads();
    }
    const float inv = rsqrtf(red[0] / (float)gs + eps);
    outb[(size_t)row * d_inner + i] = v * inv * nw[i];
}

__global__ void k_mamba_norm(const float* proj, const float* yraw, const float* nw, float* out, int gs, float eps) {""")

# 2) Impl field: d_xbcm
rep("""    float *d_projb = nullptr, *d_ynormb = nullptr, *d_yb = nullptr;""",
"""    float *d_projb = nullptr, *d_ynormb = nullptr, *d_yb = nullptr, *d_xbcm = nullptr;""")

# 3) init alloc
rep("""            cu(cudaMalloc((void**)&I.d_ynormb, (size_t)nb * (size_t)g.ssm_inner * sizeof(float)), "d_ynormb");""",
"""            cu(cudaMalloc((void**)&I.d_ynormb, (size_t)nb * (size_t)g.ssm_inner * sizeof(float)), "d_ynormb");
            cu(cudaMalloc((void**)&I.d_xbcm, (size_t)nb * (size_t)(g.ssm_inner + 2 * g.ssm_group * g.ssm_state) * sizeof(float)), "d_xbcm");""")

# 4) destructor
rep("""        if (I.d_ynormb) cudaFree(I.d_ynormb);""",
"""        if (I.d_ynormb) cudaFree(I.d_ynormb);
        if (I.d_xbcm) cudaFree(I.d_xbcm);""")

# 5) mamba_batch: replace the per-token loop with the batched kernels
rep("""    strata::kernels::native_quantize_q8_1(d_ynormb, d_xqb, (int)d_inner, n, st);
    quantize_cols(d_ynormb, d_xqb, (int)d_inner, n);""".replace("strata::kernels::native_quantize_q8_1(d_ynormb, d_xqb, (int)d_inner, n, st);\n    ", ""),
"""    quantize_cols(d_ynormb, d_xqb, (int)d_inner, n);""")
rep("""    for (int i = 0; i < n; ++i) {
        const float* proj = d_projb + (size_t)i * (size_t)d_in_proj;
        k_mamba_conv<<<(unsigned)((conv_dim + 255) / 256), 256, 0, st>>>(proj, L.cw, L.cb, L.conv_st, d_xbc, (int)d_inner,
                                                                        (int)conv_dim, (int)d_conv);
        k_mamba_scan<<<(unsigned)n_head, (unsigned)head_dim, 0, st>>>(proj, d_xbc, L.dt_b, L.A, L.D, L.ssm_st, d_yraw,
                                                                     (int)n_head, (int)head_dim, (int)d_state, (int)n_group,
                                                                     (int)(d_inner + conv_dim), (int)d_inner,
                                                                     (int)(d_inner + n_group * d_state));
        k_mamba_norm<<<(unsigned)n_group, (unsigned)gs, 0, st>>>(proj, d_yraw, L.nw, d_ynormb + (size_t)i * (size_t)d_inner,
                                                                 (int)gs, (float)g->eps);
    }""",
"""    k_mamba_conv_b<<<(unsigned)((conv_dim + 255) / 256), 256, 0, st>>>(d_projb, L.cw, L.cb, L.conv_st, d_xbcm, n, (int)d_inner,
                                                                     (int)conv_dim, (int)d_conv, (int)d_in_proj);
    k_mamba_scan_b<<<(unsigned)n_head, (unsigned)head_dim, 0, st>>>(d_projb, d_xbcm, L.dt_b, L.A, L.D, L.ssm_st, d_attnb, n,
                                                                  (int)n_head, (int)head_dim, (int)d_state, (int)n_group,
                                                                  (int)(d_inner + conv_dim), (int)d_inner,
                                                                  (int)(d_inner + n_group * d_state), (int)d_in_proj,
                                                                  (int)conv_dim);
    k_mamba_norm_b<<<dim3((unsigned)n_group, (unsigned)n), (unsigned)gs, 0, st>>>(d_projb, d_attnb, L.nw, d_ynormb, n,
                                                                                (int)d_inner, (int)gs, (float)g->eps,
                                                                                (int)d_in_proj);""")

io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("mamba batch kernels patched")
