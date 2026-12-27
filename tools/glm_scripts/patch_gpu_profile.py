import io
p = "C:/Projects/Strata-3060Ti/tmp/wt-nemotron-1217/engine/src/nemotron/nemotron_gpu.cu"
s = io.open(p, encoding="utf-8").read()


def rep(old, new, cnt=1):
    global s
    c = s.count(old)
    assert c == cnt, (c, cnt, old[:90])
    s = s.replace(old, new)


# profiling fields
rep("""    std::vector<int> idx_host_b;""",
"""    std::vector<int> idx_host_b;

    // optional per-layer profile (STRATA_NEMOTRON_PROFILE=1): CUDA events around each trunk layer
    bool prof = false;
    int prof_left = 0;
    std::vector<cudaEvent_t> prof_ev;""")

# init: create events
rep("""        I.idx_host.assign((size_t)g.n_expert_used, 0);
        {""",
"""        I.idx_host.assign((size_t)g.n_expert_used, 0);
        if (std::getenv("STRATA_NEMOTRON_PROFILE") != nullptr) {
            I.prof = true;
            I.prof_left = 3;
            I.prof_ev.resize((size_t)g.n_trunk + 1);
            for (auto& e : I.prof_ev) cu(cudaEventCreate(&e), "event create");
        }
        {""")

# destructor: destroy events
rep("""        if (I.d_attn) cudaFree(I.d_attn);""",
"""        for (auto& e : I.prof_ev) if (e) cudaEventDestroy(e);
        if (I.d_attn) cudaFree(I.d_attn);""")

# step_many: record events around layers (and print summary after the 3rd batch)
rep("""    for (uint64_t il = 0; il < g.n_trunk; ++il) {
        const LayerWeights& lw = w.layers[(size_t)il];
        k_rmsnorm_rows<<<(unsigned)n, 256, 0, I.st>>>(I.d_xb, I.layers[(size_t)il].norm, I.d_xnb, (int)e, (float)g.eps);
        strata::kernels::native_quantize_q8_1(I.d_xnb, I.d_xqb, (int)e, n, I.st);
        if (lw.is_mamba) I.mamba_batch(il, n);
        else if (lw.is_attn) I.attn_batch(il, n);
        else I.moe_batch(il, n);
    }""",
"""    const bool prof_on = I.prof && I.prof_left > 0;
    if (prof_on) cu(cudaEventRecord(I.prof_ev[0], I.st), "prof ev0");
    for (uint64_t il = 0; il < g.n_trunk; ++il) {
        const LayerWeights& lw = w.layers[(size_t)il];
        k_rmsnorm_rows<<<(unsigned)n, 256, 0, I.st>>>(I.d_xb, I.layers[(size_t)il].norm, I.d_xnb, (int)e, (float)g.eps);
        strata::kernels::native_quantize_q8_1(I.d_xnb, I.d_xqb, (int)e, n, I.st);
        if (lw.is_mamba) I.mamba_batch(il, n);
        else if (lw.is_attn) I.attn_batch(il, n);
        else I.moe_batch(il, n);
        if (prof_on) cu(cudaEventRecord(I.prof_ev[(size_t)il + 1], I.st), "prof ev");
    }""")

rep("""    I.d2h(logits_.data(), I.d_y, (int)g.n_vocab);
    I.d2h(I.x_.data(), I.d_xb + (size_t)(n - 1) * (size_t)e, (int)e);
    I.sync();
    pos_ += n;""",
"""    I.d2h(logits_.data(), I.d_y, (int)g.n_vocab);
    I.d2h(I.x_.data(), I.d_xb + (size_t)(n - 1) * (size_t)e, (int)e);
    I.sync();
    if (prof_on) {
        double sm = 0, sa = 0, sf = 0;
        for (uint64_t il = 0; il < g.n_trunk; ++il) {
            float ms = 0.0f;
            cu(cudaEventElapsedTime(&ms, I.prof_ev[(size_t)il], I.prof_ev[(size_t)il + 1]), "elapsed");
            const LayerWeights& lw = w.layers[(size_t)il];
            if (lw.is_mamba) sm += ms;
            else if (lw.is_attn) sa += ms;
            else sf += ms;
        }
        const double tot = sm + sa + sf;
        std::printf("profile batch n=%d: mamba %.2f ms (%.2f/tok), attn %.2f (%.2f/tok), moe %.2f (%.2f/tok), total %.2f (%.2f/tok); hits %llu misses %llu\\n",
                    n, sm, sm / n, sa, sa / n, sf, sf / n, tot, tot / n, (unsigned long long)I.hits, (unsigned long long)I.misses);
        std::fflush(stdout);
        if (--I.prof_left == 0) I.prof = false;
    }
    pos_ += n;""")

io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("profile patch ok")
