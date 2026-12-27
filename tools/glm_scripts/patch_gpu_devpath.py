import io
p = "C:/Projects/Strata-3060Ti/tmp/wt-nemotron-1217/engine/src/nemotron/nemotron_gpu.cu"
s = io.open(p, encoding="utf-8").read()
n0 = len(s)


def rep(old, new, cnt=1):
    global s
    c = s.count(old)
    assert c == cnt, (c, cnt, old[:80])
    s = s.replace(old, new)


# 1) init cycle: per-layer norm upload
rep("""            const LayerWeights& lw = w.layers[(size_t)il];
            Impl::Layer& L = I.layers[(size_t)il];
            if (lw.is_mamba) {""",
"""            const LayerWeights& lw = w.layers[(size_t)il];
            Impl::Layer& L = I.layers[(size_t)il];
            L.norm = I.upload_f32(*lw.attn_norm);
            if (lw.is_mamba) {""")

# 2) moe branch init: gate + bias
rep("""            } else {
                L.up_shexp = I.upload_mat(*lw.ffn_up_shexp);
                L.down_shexp = I.upload_mat(*lw.ffn_down_shexp);""",
"""            } else {
                L.gate = I.upload_f32(*lw.ffn_gate_inp);
                L.gbias = I.upload_f32(*lw.exp_probs_b);
                L.up_shexp = I.upload_mat(*lw.ffn_up_shexp);
                L.down_shexp = I.upload_mat(*lw.ffn_down_shexp);""")

# 3) scratch allocations
rep("""        cu(cudaMalloc((void**)&I.d_ynorm, (size_t)g.ssm_inner * sizeof(float)), "d_ynorm");""",
"""        cu(cudaMalloc((void**)&I.d_ynorm, (size_t)g.ssm_inner * sizeof(float)), "d_ynorm");
        cu(cudaMalloc((void**)&I.d_xn, (size_t)e * sizeof(float)), "d_xn");
        cu(cudaMalloc((void**)&I.d_router, (size_t)g.n_expert * sizeof(float)), "d_router");
        cu(cudaMalloc((void**)&I.d_idx, (size_t)g.n_expert_used * sizeof(int)), "d_idx");
        cu(cudaMalloc((void**)&I.d_w, (size_t)g.n_expert_used * sizeof(float)), "d_w");
        I.d_outnorm = I.upload_f32(*w.output_norm);
        I.idx_host.assign((size_t)g.n_expert_used, 0);""")

# 4) mamba(): no host quantize, end with k_add_dev
rep("""    quant_from_host(xn_.data(), (int)e);
    mmvq_q1(L.ssm_in, d_proj);""",
"""    mmvq_q1(L.ssm_in, d_proj);""")
rep("""    strata::kernels::native_quantize_q8_1(d_ynorm, d_xq, (int)d_inner, 1, st);
    strata::kernels::native_mmvq(L.ssm_out.type, L.ssm_out.w, d_xq, d_y, (int)d_inner, (int)e, 1, st);
    d2h(out_.data(), d_y, (int)e);
    sync();
}""",
"""    strata::kernels::native_quantize_q8_1(d_ynorm, d_xq, (int)d_inner, 1, st);
    strata::kernels::native_mmvq(L.ssm_out.type, L.ssm_out.w, d_xq, d_y, (int)d_inner, (int)e, 1, st);
    k_add_dev<<<(unsigned)((e + 255) / 256), 256, 0, st>>>(d_x, d_y, (int)e);
}""")

# 5) attn(): no host quantize, end with k_add_dev
rep("""    quant_from_host(xn_.data(), (int)e);
    mmvq_q1(L.aq, d_q);""",
"""    mmvq_q1(L.aq, d_q);""")
rep("""    strata::kernels::native_quantize_q8_1(d_attn, d_xq, (int)(n_head * vlen), 1, st);
    strata::kernels::native_mmvq(L.ao.type, L.ao.w, d_xq, d_y, (int)L.ao.n_in, (int)L.ao.n_out, 1, st);
    d2h(out_.data(), d_y, (int)e);
    sync();
}""",
"""    strata::kernels::native_quantize_q8_1(d_attn, d_xq, (int)(n_head * vlen), 1, st);
    strata::kernels::native_mmvq(L.ao.type, L.ao.w, d_xq, d_y, (int)L.ao.n_in, (int)L.ao.n_out, 1, st);
    k_add_dev<<<(unsigned)((e + 255) / 256), 256, 0, st>>>(d_x, d_y, (int)e);
}""")

# 6) moe(): replace the whole function
a = s.index("void GpuForward::Impl::moe(uint64_t il) {")
b = s.index("// ---------------------------------------------------------------- GpuForward")
new_moe = """void GpuForward::Impl::moe(uint64_t il) {
    const Layer& L = layers[(size_t)il];
    const LayerWeights& lw = w->layers[(size_t)il];
    const int64_t e = (int64_t)g->n_embd;
    const int64_t n_exp = (int64_t)g->n_expert;
    const int64_t used = (int64_t)g->n_expert_used;
    const int64_t ff = (int64_t)g->expert_ff;
    const int64_t sff = (int64_t)g->shared_ff;

    k_gate_f32<<<(unsigned)((n_exp + 127) / 128), 128, 0, st>>>(L.gate, d_xn, d_router, (int)e, (int)n_exp);
    k_moe_topk<<<1, 256, 0, st>>>(d_router, L.gbias, d_idx, d_w, (int)n_exp, (int)used, (float)g->expert_weights_scale,
                                  (int)g->expert_weights_norm);
    cu(cudaMemcpyAsync(idx_host.data(), d_idx, (size_t)used * sizeof(int), cudaMemcpyDeviceToHost, st), "idx d2h");
    sync();

    const size_t up_rb = strata::quant::row_bytes((int)lw.ffn_up_exps->type, e);
    for (int64_t i = 0; i < used; ++i) {
        const int ex = idx_host[(size_t)i];
        const int s = expert_slot(il, ex);
        const uint8_t* slot = d_slots + (size_t)s * (size_t)slot_bytes;
        const uint8_t* dn_ptr = slot + (size_t)ff * up_rb;
        strata::kernels::native_mmvq((int)lw.ffn_up_exps->type, slot, d_xq, d_ff, (int)e, (int)ff, 1, st);
        k_relu_sqr<<<(unsigned)((ff + 255) / 256), 256, 0, st>>>(d_ff, (int)ff);
        strata::kernels::native_quantize_q8_1(d_ff, d_xq2, (int)ff, 1, st);
        strata::kernels::native_mmvq((int)lw.ffn_down_exps->type, dn_ptr, d_xq2, d_moe_out + (size_t)i * (size_t)e,
                                     (int)ff, (int)e, 1, st);
    }
    // shared expert: up_shexp -> relu^2 -> down_shexp
    strata::kernels::native_mmvq(L.up_shexp.type, L.up_shexp.w, d_xq, d_ff, (int)e, (int)sff, 1, st);
    k_relu_sqr<<<(unsigned)((sff + 255) / 256), 256, 0, st>>>(d_ff, (int)sff);
    strata::kernels::native_quantize_q8_1(d_ff, d_xq2, (int)sff, 1, st);
    strata::kernels::native_mmvq(L.down_shexp.type, L.down_shexp.w, d_xq2, d_moe_out + (size_t)used * (size_t)e,
                                 (int)sff, (int)e, 1, st);
    k_moe_accum<<<(unsigned)((e + 255) / 256), 256, 0, st>>>(d_moe_out, d_w, d_x, (int)used, (int)e);
}

"""
s = s[:a] + new_moe + s[b:]

# 7) step(): device-resident body
rep("""    I.pos = pos_;
    dequant_row_to(I.embed_cpu, token, I.x_.data());
    for (uint64_t il = 0; il < g.n_trunk; ++il) {
        const LayerWeights& lw = w.layers[(size_t)il];
        I.rmsnorm(I.x_.data(), f32_ptr(f, *lw.attn_norm), I.xn_.data(), (float)g.eps);
        if (lw.is_mamba) I.mamba(il);
        else if (lw.is_attn) I.attn(il);
        else I.moe(il);
        for (uint64_t j = 0; j < g.n_embd; ++j) I.x_[(size_t)j] += I.out_[(size_t)j];
    }
    I.rmsnorm(I.x_.data(), f32_ptr(f, *w.output_norm), I.xn_.data(), (float)g.eps);
    I.quant_from_host(I.xn_.data(), (int)g.n_embd);
    strata::kernels::native_mmvq(I.head.type, I.head.w, I.d_xq, I.d_y, (int)I.head.n_in, (int)I.head.n_out, 1, I.st);
    I.d2h(logits_.data(), I.d_y, (int)g.n_vocab);
    I.sync();
    ++pos_;""",
"""    I.pos = pos_;
    dequant_row_to(I.embed_cpu, token, I.x_.data());
    cu(cudaMemcpyAsync(I.d_x, I.x_.data(), (size_t)g.n_embd * sizeof(float), cudaMemcpyHostToDevice, I.st), "embed h2d");
    for (uint64_t il = 0; il < g.n_trunk; ++il) {
        const LayerWeights& lw = w.layers[(size_t)il];
        k_rmsnorm_dev<<<1, 256, 0, I.st>>>(I.d_x, I.layers[(size_t)il].norm, I.d_xn, (int)g.n_embd, (float)g.eps);
        strata::kernels::native_quantize_q8_1(I.d_xn, I.d_xq, (int)g.n_embd, 1, I.st);
        if (lw.is_mamba) I.mamba(il);
        else if (lw.is_attn) I.attn(il);
        else I.moe(il);
    }
    k_rmsnorm_dev<<<1, 256, 0, I.st>>>(I.d_x, I.d_outnorm, I.d_xn, (int)g.n_embd, (float)g.eps);
    strata::kernels::native_quantize_q8_1(I.d_xn, I.d_xq, (int)g.n_embd, 1, I.st);
    strata::kernels::native_mmvq(I.head.type, I.head.w, I.d_xq, I.d_y, (int)I.head.n_in, (int)I.head.n_out, 1, I.st);
    I.d2h(logits_.data(), I.d_y, (int)g.n_vocab);
    I.d2h(I.x_.data(), I.d_x, (int)g.n_embd);
    I.sync();
    ++pos_;""")

# 8) destructor frees
rep("""        if (I.d_conv_st) cudaFree(I.d_conv_st);
        if (I.d_ssm_st) cudaFree(I.d_ssm_st);""",
"""        if (I.d_conv_st) cudaFree(I.d_conv_st);
        if (I.d_ssm_st) cudaFree(I.d_ssm_st);
        if (I.d_xn) cudaFree(I.d_xn);
        if (I.d_outnorm) cudaFree(I.d_outnorm);
        if (I.d_router) cudaFree(I.d_router);
        if (I.d_idx) cudaFree(I.d_idx);
        if (I.d_w) cudaFree(I.d_w);""")
rep("""            if (L.A) cudaFree(L.A);
            if (L.D) cudaFree(L.D);
            if (L.nw) cudaFree(L.nw);""",
"""            if (L.A) cudaFree(L.A);
            if (L.D) cudaFree(L.D);
            if (L.nw) cudaFree(L.nw);
            if (L.norm) cudaFree(L.norm);
            if (L.gate) cudaFree(L.gate);
            if (L.gbias) cudaFree(L.gbias);""")

io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("patched, delta chars", len(s) - n0)
