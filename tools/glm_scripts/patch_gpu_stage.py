import io
p = "C:/Projects/Strata-3060Ti/tmp/wt-nemotron-1217/engine/src/nemotron/nemotron_gpu.cu"
s = io.open(p, encoding="utf-8").read()


def rep(old, new, cnt=1):
    global s
    c = s.count(old)
    assert c == cnt, (c, cnt, old[:90])
    s = s.replace(old, new)


# fields: pinned staging ring
rep("""    uint64_t tick = 0;

    size_t dense_bytes = 0;""",
"""    uint64_t tick = 0;

    // pinned staging ring for the slot uploads (host memcpy -> pinned -> H2D DMA), kStage stages
    static constexpr int kStage = 8;
    uint8_t* h_stage[kStage] = {};
    cudaEvent_t stage_ev[kStage] = {};
    int stage_next = 0;

    size_t dense_bytes = 0;""")

# init: allocate the stage ring right after d_slots allocation
rep("""        if (I.n_slots > 0) {
            cu(cudaMalloc((void**)&I.d_slots, (size_t)I.n_slots * slot_bytes), "d_slots");
            I.slots_bytes = (size_t)I.n_slots * slot_bytes;
        }""",
"""        if (I.n_slots > 0) {
            cu(cudaMalloc((void**)&I.d_slots, (size_t)I.n_slots * slot_bytes), "d_slots");
            I.slots_bytes = (size_t)I.n_slots * slot_bytes;
            for (int k = 0; k < Impl::kStage; ++k) {
                cu(cudaHostAlloc((void**)&I.h_stage[k], slot_bytes, cudaHostAllocDefault), "h_stage");
                cu(cudaEventCreateWithFlags(&I.stage_ev[k], cudaEventDisableTiming), "stage_ev");
            }
        }""")

# destructor
rep("""        if (I.d_slots) cudaFree(I.d_slots);""",
"""        if (I.d_slots) cudaFree(I.d_slots);
        for (int k = 0; k < Impl::kStage; ++k) {
            if (I.h_stage[k]) cudaFreeHost(I.h_stage[k]);
            if (I.stage_ev[k]) cudaEventDestroy(I.stage_ev[k]);
        }""")

# expert_slot: staged upload
rep("""    uint8_t* dst = d_slots + (size_t)s * (size_t)slot_bytes;
    cu(cudaMemcpyAsync(dst, up, (size_t)ff * up_row, cudaMemcpyHostToDevice, st), "slot up h2d");
    cu(cudaMemcpyAsync(dst + (size_t)ff * up_row, dn, (size_t)e * dn_row, cudaMemcpyHostToDevice, st), "slot down h2d");""",
"""    uint8_t* dst = d_slots + (size_t)s * (size_t)slot_bytes;
    const int k = stage_next++ % kStage;
    cu(cudaEventSynchronize(stage_ev[k]), "stage wait");
    std::memcpy(h_stage[k], up, (size_t)ff * up_row);
    std::memcpy(h_stage[k] + (size_t)ff * up_row, dn, (size_t)e * dn_row);
    cu(cudaMemcpyAsync(dst, h_stage[k], (size_t)slot_bytes, cudaMemcpyHostToDevice, st), "slot h2d");
    cu(cudaEventRecord(stage_ev[k], st), "stage ev");""")

io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("staging ring patched")
