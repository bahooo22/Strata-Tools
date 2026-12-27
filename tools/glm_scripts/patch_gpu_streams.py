import io
p = "C:/Projects/Strata-3060Ti/tmp/wt-nemotron-1217/engine/src/nemotron/nemotron_gpu.cu"
s = io.open(p, encoding="utf-8").read()


def rep(old, new, cnt=1):
    global s
    c = s.count(old)
    assert c == cnt, (c, cnt, old[:90])
    s = s.replace(old, new)


# 1) fields
rep("""    // pinned staging ring for the slot uploads (host memcpy -> pinned -> H2D DMA), kStage stages
    static constexpr int kStage = 8;
    uint8_t* h_stage[kStage] = {};
    cudaEvent_t stage_ev[kStage] = {};
    int stage_next = 0;""",
"""    // pinned staging ring for the slot uploads (host memcpy -> pinned -> H2D DMA), kStage stages
    static constexpr int kStage = 8;
    uint8_t* h_stage[kStage] = {};
    cudaEvent_t stage_ev[kStage] = {};
    int stage_next = 0;
    // copy stream: slot DMAs run on st_copy; the compute stream waits on the per-slot ready events
    cudaStream_t st_copy = nullptr;
    std::vector<cudaEvent_t> slot_ev;
    std::vector<int> slot_sel;   // scratch: slot index per selected expert in the current layer""")

# 2) init: stream + events
rep("""            for (int k = 0; k < Impl::kStage; ++k) {
                cu(cudaHostAlloc((void**)&I.h_stage[k], slot_bytes, cudaHostAllocDefault), "h_stage");
                cu(cudaEventCreateWithFlags(&I.stage_ev[k], cudaEventDisableTiming), "stage_ev");
            }
        }""",
"""            cu(cudaStreamCreateWithFlags(&I.st_copy, cudaStreamNonBlocking), "st_copy");
            I.slot_ev.resize((size_t)I.n_slots);
            for (auto& e : I.slot_ev) cu(cudaEventCreateWithFlags(&e, cudaEventDisableTiming), "slot_ev");
            for (int k = 0; k < Impl::kStage; ++k) {
                cu(cudaHostAlloc((void**)&I.h_stage[k], slot_bytes, cudaHostAllocDefault), "h_stage");
                cu(cudaEventCreateWithFlags(&I.stage_ev[k], cudaEventDisableTiming), "stage_ev");
            }
        }
        I.slot_sel.assign((size_t)g.n_expert_used * (size_t)Impl::kMaxBatch, -1);""")

# 3) destructor
rep("""        for (int k = 0; k < Impl::kStage; ++k) {
            if (I.h_stage[k]) cudaFreeHost(I.h_stage[k]);
            if (I.stage_ev[k]) cudaEventDestroy(I.stage_ev[k]);
        }""",
"""        for (int k = 0; k < Impl::kStage; ++k) {
            if (I.h_stage[k]) cudaFreeHost(I.h_stage[k]);
            if (I.stage_ev[k]) cudaEventDestroy(I.stage_ev[k]);
        }
        for (auto& e : I.slot_ev) if (e) cudaEventDestroy(e);
        if (I.st_copy) cudaStreamDestroy(I.st_copy);""")

# 4) expert_slot: copy on st_copy + record the slot event
rep("""    cu(cudaMemcpyAsync(dst, h_stage[k], (size_t)slot_bytes, cudaMemcpyHostToDevice, st), "slot h2d");
    cu(cudaEventRecord(stage_ev[k], st), "stage ev");""",
"""    cu(cudaMemcpyAsync(dst, h_stage[k], (size_t)slot_bytes, cudaMemcpyHostToDevice, st_copy), "slot h2d");
    cu(cudaEventRecord(stage_ev[k], st_copy), "stage ev");
    cu(cudaEventRecord(slot_ev[s], st_copy), "slot ev");""")

# 5) step(): single-token moe - two phases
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

    k_gate_f32<<<(unsigned)n_exp, 256, 0, st>>>(L.gate, d_xn, d_router, (int)e, (int)n_exp);
    k_moe_topk<<<1, 256, 0, st>>>(d_router, L.gbias, d_idx, d_w, (int)n_exp, (int)used, (float)g->expert_weights_scale,
                                  (int)g->expert_weights_norm);
    cu(cudaMemcpyAsync(idx_host.data(), d_idx, (size_t)used * sizeof(int), cudaMemcpyDeviceToHost, st), "idx d2h");
    sync();

    // phase A: slots (copies run on the copy stream)
    for (int64_t i = 0; i < used; ++i) slot_sel[(size_t)i] = expert_slot(il, idx_host[(size_t)i]);

    const size_t up_rb = strata::quant::row_bytes((int)lw.ffn_up_exps->type, e);
    for (int64_t i = 0; i < used; ++i) {
        const int s = slot_sel[(size_t)i];
        cu(cudaStreamWaitEvent(st, slot_ev[(size_t)s], 0), "wait slot");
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

# 6) moe_batch: two phases
rep("""    const size_t up_rb = strata::quant::row_bytes((int)lw.ffn_up_exps->type, e);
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
    }""",
"""    // phase A: all slots of the batch (slot DMAs go on st_copy)
    for (int i = 0; i < n; ++i)
        for (int64_t j = 0; j < used; ++j)
            slot_sel[(size_t)i * (size_t)used + (size_t)j] = expert_slot(il, idx_host_b[(size_t)i * (size_t)used + (size_t)j]);
    // phase B: expert computations on the compute stream, each waiting for its slot
    const size_t up_rb = strata::quant::row_bytes((int)lw.ffn_up_exps->type, e);
    const size_t xq_col = (size_t)(e / 32) * 36;   // one q8_1 column of the e-wide activation
    for (int i = 0; i < n; ++i) {
        const uint8_t* xcol = reinterpret_cast<const uint8_t*>(d_xqb) + (size_t)i * xq_col;
        for (int64_t j = 0; j < used; ++j) {
            const int s = slot_sel[(size_t)i * (size_t)used + (size_t)j];
            cu(cudaStreamWaitEvent(st, slot_ev[(size_t)s], 0), "wait slot");
            const uint8_t* slot = d_slots + (size_t)s * (size_t)slot_bytes;
            const uint8_t* dn_ptr = slot + (size_t)ff * up_rb;
            strata::kernels::native_mmvq((int)lw.ffn_up_exps->type, slot, xcol, d_ff, (int)e, (int)ff, 1, st);
            k_relu_sqr<<<(unsigned)((ff + 255) / 256), 256, 0, st>>>(d_ff, (int)ff);
            strata::kernels::native_quantize_q8_1(d_ff, d_xq2, (int)ff, 1, st);
            strata::kernels::native_mmvq((int)lw.ffn_down_exps->type, dn_ptr, d_xq2,
                                         d_moeb + ((size_t)i * (size_t)used + (size_t)j) * (size_t)e, (int)ff, (int)e, 1, st);
        }
    }""")

io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("two-stream slot prefetch patched")
