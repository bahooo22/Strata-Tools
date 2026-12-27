import io
p = "C:/Projects/Strata-3060Ti/tmp/wt-nemotron-1217/engine/src/nemotron/nemotron_gpu.cu"
s = io.open(p, encoding="utf-8").read()
n0 = len(s)


def rep(old, new, cnt=1):
    global s
    c = s.count(old)
    assert c == cnt, (c, cnt, old[:90])
    s = s.replace(old, new)


# ---- 1) k_rmsnorm_dev -> row-based k_rmsnorm_rows
rep("""__global__ void k_rmsnorm_dev(const float* x, const float* w, float* y, int n, float eps) {
    __shared__ float red[256];
    const int t = threadIdx.x;""",
"""__global__ void k_rmsnorm_rows(const float* X, const float* w, float* Y, int n, float eps) {
    const int row = blockIdx.x;
    const float* x = X + (size_t)row * n;
    float* y = Y + (size_t)row * n;
    __shared__ float red[256];
    const int t = threadIdx.x;""")
rep("k_rmsnorm_dev<<<1, 256, 0, I.st>>>", "k_rmsnorm_rows<<<1, 256, 0, I.st>>>", 2)

# ---- 2) k_moe_topk: row-indexed by blockIdx.x
rep("""__global__ void k_moe_topk(const float* logits, const float* bias, int* idx_out, float* w_out, int n_exp, int used,
                           float wscale, int wnorm) {
    __shared__ float probs[256];
    __shared__ float sel[256];
    __shared__ float bval[256];
    __shared__ int bidx[256];
    const int i = threadIdx.x;""",
"""__global__ void k_moe_topk(const float* logits_all, const float* bias, int* idx_all, float* w_all, int n_exp, int used,
                           float wscale, int wnorm) {
    __shared__ float probs[256];
    __shared__ float sel[256];
    __shared__ float bval[256];
    __shared__ int bidx[256];
    const int r0 = blockIdx.x;
    const float* logits = logits_all + (size_t)r0 * n_exp;
    int* idx_out = idx_all + (size_t)r0 * used;
    float* w_out = w_all + (size_t)r0 * used;
    const int i = threadIdx.x;""")

# ---- 3) batched kernels after k_moe_accum
rep("""__global__ void k_moe_accum(const float* rows, const float* w, float* x, int used, int e) {
    const int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i >= e) return;
    float v = rows[(size_t)used * (size_t)e + i];
    for (int k = 0; k < used; ++k) v += w[k] * rows[(size_t)k * (size_t)e + i];
    x[i] += v;
}

}  // namespace""",
"""__global__ void k_moe_accum(const float* rows, const float* w, float* x, int used, int e) {
    const int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i >= e) return;
    float v = rows[(size_t)used * (size_t)e + i];
    for (int k = 0; k < used; ++k) v += w[k] * rows[(size_t)k * (size_t)e + i];
    x[i] += v;
}

// ---- batched prefill (up to 8 tokens): grid.y = token row
__global__ void k_gate_f32_b(const float* w, const float* X, float* Y, int n_in, int n_out) {
    const int r = blockIdx.x, i = blockIdx.y;
    const float* row = w + (size_t)r * n_in;
    const float* x = X + (size_t)i * n_in;
    float s = 0.0f;
    for (int j = threadIdx.x; j < n_in; j += blockDim.x) s += row[j] * x[j];
    __shared__ float red[256];
    red[threadIdx.x] = s;
    __syncthreads();
    for (int off = 128; off > 0; off >>= 1) {
        if (threadIdx.x < off) red[threadIdx.x] += red[threadIdx.x + off];
        __syncthreads();
    }
    if (threadIdx.x == 0) Y[(size_t)i * n_out + r] = red[0];
}

__global__ void k_moe_accum_b(const float* sh, const float* ex, const float* w, float* X, int used, int e) {
    const int row = blockIdx.y;
    const int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i >= e) return;
    float v = sh[(size_t)row * e + i];
    for (int k = 0; k < used; ++k) v += w[(size_t)row * used + k] * ex[((size_t)row * used + k) * (size_t)e + i];
    X[(size_t)row * e + i] += v;
}

}  // namespace""")

# ---- 4) Impl fields: batch buffers (after idx_host)
rep("""    int* d_idx = nullptr;
    float* d_w = nullptr;
    std::vector<int> idx_host;""",
"""    int* d_idx = nullptr;
    float* d_w = nullptr;
    std::vector<int> idx_host;

    // batched prefill buffers (up to kMaxBatch tokens)
    static constexpr int kMaxBatch = 8;
    float *d_xb = nullptr, *d_xnb = nullptr, *d_xqb = nullptr, *d_xq2b = nullptr;
    float *d_projb = nullptr, *d_ynormb = nullptr, *d_yb = nullptr;
    float *d_qb = nullptr, *d_kb = nullptr, *d_vb = nullptr, *d_attnb = nullptr;
    float *d_routerb = nullptr, *d_wb = nullptr;
    int* d_idxb = nullptr;
    float *d_ffb = nullptr, *d_moeb = nullptr, *d_moesb = nullptr;
    std::vector<int> idx_host_b;""")

# ---- 5) Impl method declarations (after moe decl)
rep("""    int expert_slot(uint64_t il, int ex);
    void mamba(uint64_t il);
    void attn(uint64_t il);
    void moe(uint64_t il);
};""",
"""    int expert_slot(uint64_t il, int ex);
    void mamba(uint64_t il);
    void attn(uint64_t il);
    void moe(uint64_t il);
    void mamba_batch(uint64_t il, int n);
    void attn_batch(uint64_t il, int n);
    void moe_batch(uint64_t il, int n);
};""")

# ---- 6) init: batch buffers allocated right after the single-token ones (d_w etc.)
rep("""        I.d_outnorm = I.upload_f32(*w.output_norm);
        I.idx_host.assign((size_t)g.n_expert_used, 0);""",
"""        I.d_outnorm = I.upload_f32(*w.output_norm);
        I.idx_host.assign((size_t)g.n_expert_used, 0);
        {
            const int nb = Impl::kMaxBatch;
            const size_t qe = (size_t)strata::kernels::native_q8_1_bytes((int)max_in, nb);
            cu(cudaMalloc((void**)&I.d_xb, (size_t)nb * (size_t)e * sizeof(float)), "d_xb");
            cu(cudaMalloc((void**)&I.d_xnb, (size_t)nb * (size_t)e * sizeof(float)), "d_xnb");
            cu(cudaMalloc((void**)&I.d_xqb, qe), "d_xqb");
            cu(cudaMalloc((void**)&I.d_xq2b, qe), "d_xq2b");
            cu(cudaMalloc((void**)&I.d_projb, (size_t)nb * (size_t)(2 * g.ssm_inner + 2 * g.ssm_group * g.ssm_state + g.ssm_dt_rank) * sizeof(float)), "d_projb");
            cu(cudaMalloc((void**)&I.d_ynormb, (size_t)nb * (size_t)g.ssm_inner * sizeof(float)), "d_ynormb");
            cu(cudaMalloc((void**)&I.d_yb, (size_t)nb * (size_t)e * sizeof(float)), "d_yb");
            cu(cudaMalloc((void**)&I.d_qb, (size_t)nb * (size_t)(g.n_head * g.key_len) * sizeof(float)), "d_qb");
            cu(cudaMalloc((void**)&I.d_kb, (size_t)nb * (size_t)I.kv_dim * sizeof(float)), "d_kb");
            cu(cudaMalloc((void**)&I.d_vb, (size_t)nb * (size_t)I.kv_dim * sizeof(float)), "d_vb");
            cu(cudaMalloc((void**)&I.d_attnb, (size_t)nb * (size_t)(g.n_head * g.value_len) * sizeof(float)), "d_attnb");
            cu(cudaMalloc((void**)&I.d_routerb, (size_t)nb * (size_t)g.n_expert * sizeof(float)), "d_routerb");
            cu(cudaMalloc((void**)&I.d_wb, (size_t)nb * (size_t)g.n_expert_used * sizeof(float)), "d_wb");
            cu(cudaMalloc((void**)&I.d_idxb, (size_t)nb * (size_t)g.n_expert_used * sizeof(int)), "d_idxb");
            cu(cudaMalloc((void**)&I.d_ffb, (size_t)nb * (size_t)std::max(g.expert_ff, g.shared_ff) * sizeof(float)), "d_ffb");
            cu(cudaMalloc((void**)&I.d_moeb, (size_t)nb * (size_t)g.n_expert_used * (size_t)e * sizeof(float)), "d_moeb");
            cu(cudaMalloc((void**)&I.d_moesb, (size_t)nb * (size_t)e * sizeof(float)), "d_moesb");
            I.idx_host_b.assign((size_t)nb * (size_t)g.n_expert_used, 0);
        }""")

# ---- 7) destructor: free batch buffers
rep("""        if (I.d_idx) cudaFree(I.d_idx);
        if (I.d_w) cudaFree(I.d_w);""",
"""        if (I.d_idx) cudaFree(I.d_idx);
        if (I.d_w) cudaFree(I.d_w);
        if (I.d_xb) cudaFree(I.d_xb);
        if (I.d_xnb) cudaFree(I.d_xnb);
        if (I.d_xqb) cudaFree(I.d_xqb);
        if (I.d_xq2b) cudaFree(I.d_xq2b);
        if (I.d_projb) cudaFree(I.d_projb);
        if (I.d_ynormb) cudaFree(I.d_ynormb);
        if (I.d_yb) cudaFree(I.d_yb);
        if (I.d_qb) cudaFree(I.d_qb);
        if (I.d_kb) cudaFree(I.d_kb);
        if (I.d_vb) cudaFree(I.d_vb);
        if (I.d_attnb) cudaFree(I.d_attnb);
        if (I.d_routerb) cudaFree(I.d_routerb);
        if (I.d_wb) cudaFree(I.d_wb);
        if (I.d_idxb) cudaFree(I.d_idxb);
        if (I.d_ffb) cudaFree(I.d_ffb);
        if (I.d_moeb) cudaFree(I.d_moeb);
        if (I.d_moesb) cudaFree(I.d_moesb);""")

# ---- 8) batch methods + GpuForward::step_many (insert before "const std::vector<float>& GpuForward::hidden() const {")
batch_code = r'''
// ---------------------------------------------------------------- batched prefill (up to kMaxBatch tokens per call)
void GpuForward::Impl::mamba_batch(uint64_t il, int n) {
    const Layer& L = layers[(size_t)il];
    const int64_t e = (int64_t)g->n_embd;
    const int64_t d_inner = (int64_t)g->ssm_inner;
    const int64_t d_state = (int64_t)g->ssm_state;
    const int64_t n_group = (int64_t)g->ssm_group;
    const int64_t n_head = (int64_t)g->ssm_dt_rank;
    const int64_t d_conv = (int64_t)g->ssm_conv;
    const int64_t head_dim = d_inner / n_head;
    const int64_t conv_dim = d_inner + 2 * n_group * d_state;
    const int64_t d_in_proj = 2 * d_inner + 2 * n_group * d_state + n_head;
    const int64_t gs = d_inner / n_group;

    strata::kernels::native_mmvq(L.ssm_in.type, L.ssm_in.w, d_xqb, d_projb, (int)e, (int)d_in_proj, n, st);
    for (int i = 0; i < n; ++i) {
        const float* proj = d_projb + (size_t)i * (size_t)d_in_proj;
        k_mamba_conv<<<(unsigned)((conv_dim + 255) / 256), 256, 0, st>>>(proj, L.cw, L.cb, L.conv_st, d_xbc, (int)d_inner,
                                                                        (int)conv_dim, (int)d_conv);
        k_mamba_scan<<<(unsigned)n_head, (unsigned)head_dim, 0, st>>>(proj, d_xbc, L.dt_b, L.A, L.D, L.ssm_st, d_yraw,
                                                                     (int)n_head, (int)head_dim, (int)d_state, (int)n_group,
                                                                     (int)(d_inner + conv_dim), (int)d_inner,
                                                                     (int)(d_inner + n_group * d_state));
        k_mamba_norm<<<(unsigned)n_group, (unsigned)gs, 0, st>>>(proj, d_yraw, L.nw, d_ynormb + (size_t)i * (size_t)d_inner,
                                                                 (int)gs, (float)g->eps);
    }
    strata::kernels::native_quantize_q8_1(d_ynormb, d_xqb, (int)d_inner, n, st);
    strata::kernels::native_mmvq(L.ssm_out.type, L.ssm_out.w, d_xqb, d_yb, (int)d_inner, (int)e, n, st);
    k_add_dev<<<(unsigned)((n * e + 255) / 256), 256, 0, st>>>(d_xb, d_yb, (int)(n * e));
}

void GpuForward::Impl::attn_batch(uint64_t il, int n) {
    const Layer& L = layers[(size_t)il];
    const int64_t e = (int64_t)g->n_embd;
    const int64_t n_head = (int64_t)g->n_head;
    const int64_t kvh = (int64_t)g->kv_heads[(size_t)il];
    const int64_t klen = (int64_t)g->key_len;
    const int64_t vlen = (int64_t)g->value_len;
    const int64_t kvd = kvh * klen;
    const int64_t qdim = n_head * klen;
    __half* kc = d_kc + (size_t)L.attn_slot * (size_t)kv_stride;
    __half* vc = d_vc + (size_t)L.attn_slot * (size_t)kv_stride;

    strata::kernels::native_mmvq(L.aq.type, L.aq.w, d_xqb, d_qb, (int)e, (int)qdim, n, st);
    strata::kernels::native_mmvq(L.ak.type, L.ak.w, d_xqb, d_kb, (int)e, (int)kvd, n, st);
    strata::kernels::native_mmvq(L.av.type, L.av.w, d_xqb, d_vb, (int)e, (int)kvd, n, st);
    for (int i = 0; i < n; ++i)
        k_kv_store<<<(unsigned)((kvd + 255) / 256), 256, 0, st>>>(d_kb + (size_t)i * (size_t)kvd, d_vb + (size_t)i * (size_t)kvd,
                                                                  kc + (size_t)(pos + i) * (size_t)kvd,
                                                                  vc + (size_t)(pos + i) * (size_t)kvd, (int)kvd);
    const float kq_scale = 1.0f / std::sqrt((float)klen);
    for (int i = 0; i < n; ++i) {
        const int64_t n_pos = pos + i + 1;
        const unsigned tb = (unsigned)((n_pos + 127) / 128);
        k_attn_scores<<<dim3((unsigned)n_head, tb), 128, 0, st>>>(d_qb + (size_t)i * (size_t)qdim, kc, d_scores, (int)n_head,
                                                                  (int)kvh, (int)klen, (int)n_pos, kq_scale);
        k_attn_softmax<<<(unsigned)n_head, 256, 0, st>>>(d_scores, (int)n_pos, (int)n_head);
        k_attn_out<<<(unsigned)n_head, (unsigned)vlen, 0, st>>>(d_scores, vc, d_attnb + (size_t)i * (size_t)(n_head * vlen),
                                                               (int)n_head, (int)kvh, (int)vlen, (int)n_pos);
    }
    strata::kernels::native_quantize_q8_1(d_attnb, d_xqb, (int)(n_head * vlen), n, st);
    strata::kernels::native_mmvq(L.ao.type, L.ao.w, d_xqb, d_yb, (int)L.ao.n_in, (int)L.ao.n_out, n, st);
    k_add_dev<<<(unsigned)((n * e + 255) / 256), 256, 0, st>>>(d_xb, d_yb, (int)(n * e));
}

void GpuForward::Impl::moe_batch(uint64_t il, int n) {
    const Layer& L = layers[(size_t)il];
    const LayerWeights& lw = w->layers[(size_t)il];
    const int64_t e = (int64_t)g->n_embd;
    const int64_t n_exp = (int64_t)g->n_expert;
    const int64_t used = (int64_t)g->n_expert_used;
    const int64_t ff = (int64_t)g->expert_ff;
    const int64_t sff = (int64_t)g->shared_ff;

    k_gate_f32_b<<<dim3((unsigned)n_exp, (unsigned)n), 256, 0, st>>>(L.gate, d_xnb, d_routerb, (int)e, (int)n_exp);
    k_moe_topk<<<(unsigned)n, 256, 0, st>>>(d_routerb, L.gbias, d_idxb, d_wb, (int)n_exp, (int)used,
                                            (float)g->expert_weights_scale, (int)g->expert_weights_norm);
    cu(cudaMemcpyAsync(idx_host_b.data(), d_idxb, (size_t)n * (size_t)used * sizeof(int), cudaMemcpyDeviceToHost, st), "idx d2h");
    sync();

    const size_t up_rb = strata::quant::row_bytes((int)lw.ffn_up_exps->type, e);
    const size_t xq_col = (size_t)(e / 32) * 36;   // one q8_1 column of the e-wide activation
    for (int i = 0; i < n; ++i) {
        const uint8_t* xcol = reinterpret_cast<const uint8_t*>(d_xqb) + (size_t)i * xq_col;
        for (int64_t j = 0; j < used; ++j) {
            const int ex = idx_host_b[(size_t)i * (size_t)used + (size_t)j];
            const int s = expert_slot(il, ex);
            const uint8_t* slot = d_slots + (size_t)s * (size_t)slot_bytes;
            const uint8_t* dn_ptr = slot + (size_t)ff * up_rb;
            strata::kernels::native_mmvq((int)lw.ffn_up_exps->type, slot, xcol, d_ff, (int)e, (int)ff, 1, st);
            k_relu_sqr<<<(unsigned)((ff + 255) / 256), 256, 0, st>>>(d_ff, (int)ff);
            strata::kernels::native_quantize_q8_1(d_ff, d_xq2, (int)ff, 1, st);
            strata::kernels::native_mmvq((int)lw.ffn_down_exps->type, dn_ptr, d_xq2,
                                         d_moeb + ((size_t)i * (size_t)used + (size_t)j) * (size_t)e, (int)ff, (int)e, 1, st);
        }
    }
    // shared expert for all n tokens at once
    strata::kernels::native_mmvq(L.up_shexp.type, L.up_shexp.w, d_xqb, d_ffb, (int)e, (int)sff, n, st);
    k_relu_sqr<<<(unsigned)((n * sff + 255) / 256), 256, 0, st>>>(d_ffb, (int)(n * sff));
    strata::kernels::native_quantize_q8_1(d_ffb, d_xq2b, (int)sff, n, st);
    strata::kernels::native_mmvq(L.down_shexp.type, L.down_shexp.w, d_xq2b, d_moesb, (int)sff, (int)e, n, st);
    k_moe_accum_b<<<dim3((unsigned)((e + 255) / 256), (unsigned)n), 256, 0, st>>>(d_moesb, d_moeb, d_wb, d_xb, (int)used, (int)e);
}

void GpuForward::step_many(const int32_t* tokens, int n) {
    if (n <= 0) return;
    if (n == 1) {
        step(tokens[0]);
        return;
    }
    Impl& I = *impl_;
    if (n > Impl::kMaxBatch) {
        for (int i = 0; i < n; ++i) step(tokens[i]);
        return;
    }
    const auto t0 = std::chrono::steady_clock::now();
    const Geometry& g = *I.g;
    const Weights& w = *I.w;
    const int64_t e = (int64_t)g.n_embd;
    I.pos = pos_;
    for (int i = 0; i < n; ++i) {
        dequant_row_to(I.embed_cpu, tokens[i], I.x_.data());
        cu(cudaMemcpyAsync(I.d_xb + (size_t)i * (size_t)e, I.x_.data(), (size_t)e * sizeof(float), cudaMemcpyHostToDevice, I.st),
           "embed h2d");
    }
    for (uint64_t il = 0; il < g.n_trunk; ++il) {
        const LayerWeights& lw = w.layers[(size_t)il];
        k_rmsnorm_rows<<<(unsigned)n, 256, 0, I.st>>>(I.d_xb, I.layers[(size_t)il].norm, I.d_xnb, (int)e, (float)g.eps);
        strata::kernels::native_quantize_q8_1(I.d_xnb, I.d_xqb, (int)e, n, I.st);
        if (lw.is_mamba) I.mamba_batch(il, n);
        else if (lw.is_attn) I.attn_batch(il, n);
        else I.moe_batch(il, n);
    }
    // final norm for all rows; logits only for the last token
    k_rmsnorm_rows<<<(unsigned)n, 256, 0, I.st>>>(I.d_xb, I.d_outnorm, I.d_xnb, (int)e, (float)g.eps);
    strata::kernels::native_quantize_q8_1(I.d_xnb, I.d_xqb, (int)e, n, I.st);
    {
        const int i = n - 1;
        const void* xq_last = reinterpret_cast<const uint8_t*>(I.d_xqb) + (size_t)i * (size_t)(e / 32) * 36;
        strata::kernels::native_mmvq(I.head.type, I.head.w, xq_last, I.d_y, (int)I.head.n_in, (int)I.head.n_out, 1, I.st);
    }
    I.d2h(logits_.data(), I.d_y, (int)g.n_vocab);
    I.d2h(I.x_.data(), I.d_xb + (size_t)(n - 1) * (size_t)e, (int)e);
    I.sync();
    pos_ += n;
    I.pos = pos_;
    hits_ = I.hits;
    misses_ = I.misses;
    last_step_ms_ = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
}

'''
rep("const std::vector<float>& GpuForward::hidden() const {", batch_code + "const std::vector<float>& GpuForward::hidden() const {")

io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("batched prefill patched, delta chars", len(s) - n0)
