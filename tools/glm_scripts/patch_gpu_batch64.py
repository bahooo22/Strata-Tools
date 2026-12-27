import io
p = "C:/Projects/Strata-3060Ti/tmp/wt-nemotron-1217/engine/src/nemotron/"
g = io.open(p + "nemotron_gpu.cu", encoding="utf-8").read()


def rep(old, new, cnt=1):
    global g
    c = g.count(old)
    assert c == cnt, (c, cnt, old[:90])
    g = g.replace(old, new)


# 1) kMaxBatch 8 -> 64
rep("    static constexpr int kMaxBatch = 8;", "    static constexpr int kMaxBatch = 64;")

# 2) helpers quantize_cols / mmvq_cols (methods of Impl, after mmvq_q1)
rep("""    void mmvq_q1(const Mat& m, float* ydev) const {
        strata::kernels::native_mmvq(m.type, m.w, d_xq, ydev, m.n_in, m.n_out, 1, st);
    }""",
"""    void mmvq_q1(const Mat& m, float* ydev) const {
        strata::kernels::native_mmvq(m.type, m.w, d_xq, ydev, m.n_in, m.n_out, 1, st);
    }
    // n columns in passes of up to 8 (the native_mmvq / native_quantize_q8_1 validated column limit)
    void quantize_cols(const float* X, void* XQ, int n_in, int n) const {
        const size_t colq = (size_t)(n_in / 32) * 36;
        for (int j = 0; j < n; j += 8) {
            const int nj = std::min(8, n - j);
            strata::kernels::native_quantize_q8_1(X + (size_t)j * n_in, reinterpret_cast<uint8_t*>(XQ) + (size_t)j * colq,
                                                  n_in, nj, st);
        }
    }
    void mmvq_cols(const Mat& m, const void* XQ, float* Y, int n) const {
        const size_t colq = (size_t)(m.n_in / 32) * 36;
        for (int j = 0; j < n; j += 8) {
            const int nj = std::min(8, n - j);
            strata::kernels::native_mmvq(m.type, m.w, reinterpret_cast<const uint8_t*>(XQ) + (size_t)j * colq,
                                         Y + (size_t)j * (size_t)m.n_out, m.n_in, m.n_out, nj, st);
        }
    }""")

# 3) mamba_batch
rep("    strata::kernels::native_mmvq(L.ssm_in.type, L.ssm_in.w, d_xqb, d_projb, (int)e, (int)d_in_proj, n, st);",
    "    mmvq_cols(L.ssm_in, d_xqb, d_projb, n);")
rep("""    strata::kernels::native_quantize_q8_1(d_ynormb, d_xqb, (int)d_inner, n, st);
    strata::kernels::native_mmvq(L.ssm_out.type, L.ssm_out.w, d_xqb, d_yb, (int)d_inner, (int)e, n, st);""",
"""    quantize_cols(d_ynormb, d_xqb, (int)d_inner, n);
    mmvq_cols(L.ssm_out, d_xqb, d_yb, n);""")

# 4) attn_batch
rep("""    strata::kernels::native_mmvq(L.aq.type, L.aq.w, d_xqb, d_qb, (int)e, (int)qdim, n, st);
    strata::kernels::native_mmvq(L.ak.type, L.ak.w, d_xqb, d_kb, (int)e, (int)kvd, n, st);
    strata::kernels::native_mmvq(L.av.type, L.av.w, d_xqb, d_vb, (int)e, (int)kvd, n, st);""",
"""    mmvq_cols(L.aq, d_xqb, d_qb, n);
    mmvq_cols(L.ak, d_xqb, d_kb, n);
    mmvq_cols(L.av, d_xqb, d_vb, n);""")
rep("""    strata::kernels::native_quantize_q8_1(d_attnb, d_xqb, (int)(n_head * vlen), n, st);
    strata::kernels::native_mmvq(L.ao.type, L.ao.w, d_xqb, d_yb, (int)L.ao.n_in, (int)L.ao.n_out, n, st);""",
"""    quantize_cols(d_attnb, d_xqb, (int)(n_head * vlen), n);
    mmvq_cols(L.ao, d_xqb, d_yb, n);""")

# 5) moe_batch shared
rep("""    strata::kernels::native_mmvq(L.up_shexp.type, L.up_shexp.w, d_xqb, d_ffb, (int)e, (int)sff, n, st);""",
"""    mmvq_cols(L.up_shexp, d_xqb, d_ffb, n);""")
rep("""    strata::kernels::native_mmvq(L.down_shexp.type, L.down_shexp.w, d_xq2b, d_moesb, (int)sff, (int)e, n, st);""",
"""    mmvq_cols(L.down_shexp, d_xq2b, d_moesb, n);""")

# 6) step_many quantize calls
rep("""        k_rmsnorm_rows<<<(unsigned)n, 256, 0, I.st>>>(I.d_xb, I.layers[(size_t)il].norm, I.d_xnb, (int)e, (float)g.eps);
        strata::kernels::native_quantize_q8_1(I.d_xnb, I.d_xqb, (int)e, n, I.st);
        if (lw.is_mamba) I.mamba_batch(il, n);""",
"""        k_rmsnorm_rows<<<(unsigned)n, 256, 0, I.st>>>(I.d_xb, I.layers[(size_t)il].norm, I.d_xnb, (int)e, (float)g.eps);
        I.quantize_cols(I.d_xnb, I.d_xqb, (int)e, n);
        if (lw.is_mamba) I.mamba_batch(il, n);""")
rep("""    k_rmsnorm_rows<<<(unsigned)n, 256, 0, I.st>>>(I.d_xb, I.d_outnorm, I.d_xnb, (int)e, (float)g.eps);
    strata::kernels::native_quantize_q8_1(I.d_xnb, I.d_xqb, (int)e, n, I.st);""",
"""    k_rmsnorm_rows<<<(unsigned)n, 256, 0, I.st>>>(I.d_xb, I.d_outnorm, I.d_xnb, (int)e, (float)g.eps);
    I.quantize_cols(I.d_xnb, I.d_xqb, (int)e, n);""")

io.open(p + "nemotron_gpu.cu", "w", encoding="utf-8", newline="\n").write(g)

m = io.open(p + "nemotron_main.cpp", encoding="utf-8").read()
old = "        const size_t bn = std::min<size_t>(8, prompt.size() - i);"
assert m.count(old) == 1
m = m.replace(old, "        const size_t bn = std::min<size_t>(64, prompt.size() - i);")
io.open(p + "nemotron_main.cpp", "w", encoding="utf-8", newline="\n").write(m)
print("batch 64 patched")
