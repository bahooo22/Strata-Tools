import io
p = "C:/Projects/Strata-3060Ti/tmp/wt-nemotron-1217/engine/src/nemotron/nemotron_gpu.cu"
s = io.open(p, encoding="utf-8").read()


def rep(old, new, cnt=1):
    global s
    c = s.count(old)
    assert c == cnt, (c, cnt, old[:90])
    s = s.replace(old, new)


# 1) new kernels
rep("""__global__ void k_mamba_conv(const float* proj, const float* cw, const float* cb, float* state, float* xbc,""",
"""// MoE grouping: gather the q8_1 activation columns of the tokens that chose one expert, and scatter the
// weighted expert outputs back into the residual stream.
__global__ void k_gather_cols(const uint8_t* src, uint8_t* dst, const int* tok, int n_pairs, int colbytes) {
    const int r = blockIdx.y;
    if (r >= n_pairs) return;
    const int b = blockIdx.x * blockDim.x + threadIdx.x;
    if (b >= colbytes) return;
    dst[(size_t)r * (size_t)colbytes + b] = src[(size_t)tok[r] * (size_t)colbytes + b];
}

__global__ void k_axpy_scatter(const float* Y, const int* tok, const float* w, float* X, int n_pairs, int e) {
    const int r = blockIdx.y;
    if (r >= n_pairs) return;
    const int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i >= e) return;
    X[(size_t)tok[r] * (size_t)e + i] += w[r] * Y[(size_t)r * (size_t)e + i];
}

__global__ void k_mamba_conv(const float* proj, const float* cw, const float* cb, float* state, float* xbc,""")

# 2) Impl fields
rep("""    float *d_xb = nullptr, *d_xnb = nullptr, *d_xqb = nullptr, *d_xq2b = nullptr;""",
"""    float *d_xb = nullptr, *d_xnb = nullptr, *d_xqb = nullptr, *d_xq2b = nullptr;
    // MoE grouping buffers: per (token, expert) pair rows of the gathered q8_1 columns and of the expert outputs
    uint8_t* d_gxq = nullptr;     // n_pairs x (e/32*36)  q8_1 columns
    uint8_t* d_gxq2 = nullptr;    // n_pairs x (ff/32*36) q8_1 columns
    float* d_gff = nullptr;       // n_pairs x ff
    float* d_ge = nullptr;        // n_pairs x e
    int* d_list_tok = nullptr;
    float* d_list_w = nullptr;""")

rep("""    std::vector<int> idx_host_b;""",
"""    std::vector<int> idx_host_b;
    std::vector<float> w_host_b;
    std::vector<int> cnt_ex, off_ex, list_tok;
    std::vector<float> list_w;""")

# 3) init allocations
rep("""            cu(cudaMalloc((void**)&I.d_xbcm, (size_t)nb * (size_t)(g.ssm_inner + 2 * g.ssm_group * g.ssm_state) * sizeof(float)), "d_xbcm");""",
"""            cu(cudaMalloc((void**)&I.d_xbcm, (size_t)nb * (size_t)(g.ssm_inner + 2 * g.ssm_group * g.ssm_state) * sizeof(float)), "d_xbcm");
            const size_t pairs = (size_t)nb * (size_t)g.n_expert_used;
            const size_t colq = (size_t)(g.n_embd / 32) * 36;
            const size_t colq2 = (size_t)(g.expert_ff / 32) * 36;
            cu(cudaMalloc((void**)&I.d_gxq, pairs * colq), "d_gxq");
            cu(cudaMalloc((void**)&I.d_gxq2, pairs * colq2), "d_gxq2");
            cu(cudaMalloc((void**)&I.d_gff, pairs * (size_t)g.expert_ff * sizeof(float)), "d_gff");
            cu(cudaMalloc((void**)&I.d_ge, pairs * (size_t)g.n_embd * sizeof(float)), "d_ge");
            cu(cudaMalloc((void**)&I.d_list_tok, pairs * sizeof(int)), "d_list_tok");
            cu(cudaMalloc((void**)&I.d_list_w, pairs * sizeof(float)), "d_list_w");
            I.idx_host_b.assign(pairs, 0);
            I.w_host_b.assign(pairs, 0.0f);
            I.cnt_ex.assign((size_t)g.n_expert, 0);
            I.off_ex.assign((size_t)g.n_expert + 1, 0);
            I.list_tok.assign(pairs, 0);
            I.list_w.assign(pairs, 0.0f);""")

# 4) destructor
rep("""        if (I.d_xbcm) cudaFree(I.d_xbcm);""",
"""        if (I.d_xbcm) cudaFree(I.d_xbcm);
        if (I.d_gxq) cudaFree(I.d_gxq);
        if (I.d_gxq2) cudaFree(I.d_gxq2);
        if (I.d_gff) cudaFree(I.d_gff);
        if (I.d_ge) cudaFree(I.d_ge);
        if (I.d_list_tok) cudaFree(I.d_list_tok);
        if (I.d_list_w) cudaFree(I.d_list_w);""")

# 5) moe_batch: grouped experts with one TC GEMM per expert
old_moe = s[s.index("void GpuForward::Impl::moe_batch(uint64_t il, int n) {"):s.index("void GpuForward::step_many(const int32_t* tokens, int n) {")]
new_moe = '''void GpuForward::Impl::moe_batch(uint64_t il, int n) {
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
    const int64_t pairs = (int64_t)n * used;
    cu(cudaMemcpyAsync(idx_host_b.data(), d_idxb, (size_t)pairs * sizeof(int), cudaMemcpyDeviceToHost, st), "idx d2h");
    cu(cudaMemcpyAsync(w_host_b.data(), d_wb, (size_t)pairs * sizeof(float), cudaMemcpyDeviceToHost, st), "w d2h");
    sync();

    // group the (token, expert) pairs by expert: counts -> offsets -> the pair lists
    std::fill(cnt_ex.begin(), cnt_ex.end(), 0);
    for (int64_t p = 0; p < pairs; ++p) ++cnt_ex[(size_t)idx_host_b[(size_t)p]];
    off_ex[0] = 0;
    for (int64_t ex = 0; ex < n_exp; ++ex) off_ex[(size_t)ex + 1] = off_ex[(size_t)ex] + cnt_ex[(size_t)ex];
    {
        std::vector<int> fill(cnt_ex);
        for (int64_t i = 0; i < n; ++i) {
            for (int64_t j = 0; j < used; ++j) {
                const size_t p = (size_t)(i * used + j);
                const size_t ex = (size_t)idx_host_b[p];
                const size_t dst = (size_t)off_ex[ex] + (size_t)fill[ex]++;
                list_tok[dst] = (int)i;
                list_w[dst] = w_host_b[p];
            }
        }
    }
    cu(cudaMemcpyAsync(d_list_tok, list_tok.data(), (size_t)pairs * sizeof(int), cudaMemcpyHostToDevice, st), "list tok");
    cu(cudaMemcpyAsync(d_list_w, list_w.data(), (size_t)pairs * sizeof(float), cudaMemcpyHostToDevice, st), "list w");

    const size_t colq = (size_t)(e / 32) * 36;
    const size_t colq2 = (size_t)(ff / 32) * 36;
    k_gather_cols<<<dim3((unsigned)((colq + 255) / 256), (unsigned)pairs), 256, 0, st>>>(d_xqb, d_gxq, d_list_tok, (int)pairs, (int)colq);

    const size_t up_rb = strata::quant::row_bytes((int)lw.ffn_up_exps->type, e);
    for (int64_t ex = 0; ex < n_exp; ++ex) {
        const int64_t k = cnt_ex[(size_t)ex];
        if (k == 0) continue;
        const int64_t off = off_ex[(size_t)ex];
        const int sl = expert_slot(il, (int)ex);
        const uint8_t* slot = d_slots + (size_t)sl * (size_t)slot_bytes;
        const uint8_t* dn_ptr = slot + (size_t)ff * up_rb;
        const auto st_up = strata::kernels::dense_i8_tc_prefill_from_q8(
            d_gxq + (size_t)off * colq, (int)lw.ffn_up_exps->type, slot, d_gff + (size_t)off * (size_t)ff, k, ff, e, ff, 0.0f, st);
        if (st_up != strata::kernels::DenseI8PrefillStatus::Submitted) {
            for (int64_t r = 0; r < k; ++r)
                strata::kernels::native_mmvq((int)lw.ffn_up_exps->type, slot,
                                             d_gxq + (size_t)(off + r) * colq, d_gff + (size_t)(off + r) * (size_t)ff,
                                             (int)e, (int)ff, 1, st);
        }
        k_relu_sqr_quantize_q8_1<<<(unsigned)(((size_t)k * (size_t)ff + 255) / 256), 256, 0, st>>>(
            d_gff + (size_t)off * (size_t)ff, reinterpret_cast<NemQ81*>(d_gxq2 + (size_t)off * colq2), (int)(k * ff));
        const auto st_dn = strata::kernels::dense_i8_tc_prefill_from_q8(
            d_gxq2 + (size_t)off * colq2, (int)lw.ffn_down_exps->type, dn_ptr, d_ge + (size_t)off * (size_t)e, k, e, ff, e, 0.0f, st);
        if (st_dn != strata::kernels::DenseI8PrefillStatus::Submitted) {
            for (int64_t r = 0; r < k; ++r)
                strata::kernels::native_mmvq((int)lw.ffn_down_exps->type, dn_ptr,
                                             d_gxq2 + (size_t)(off + r) * colq2, d_ge + (size_t)(off + r) * (size_t)e,
                                             (int)ff, (int)e, 1, st);
        }
    }
    k_axpy_scatter<<<dim3((unsigned)((e + 255) / 256), (unsigned)pairs), 256, 0, st>>>(d_ge, d_list_tok, d_list_w, d_xb, (int)pairs, (int)e);

    // shared expert for all n tokens at once
    mmvq_cols(L.up_shexp, d_xqb, d_ffb, n);
    k_relu_sqr_quantize_q8_1<<<(unsigned)((n * sff + 255) / 256), 256, 0, st>>>(d_ffb, reinterpret_cast<NemQ81*>(d_xq2b),
                                                                               (int)(n * sff));
    mmvq_cols(L.down_shexp, d_xq2b, d_moesb, n);
    k_add_dev<<<(unsigned)((n * e + 255) / 256), 256, 0, st>>>(d_xb, d_moesb, (int)(n * e));
}

'''
s = s.replace(old_moe, new_moe)

io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("moe grouping patched")
