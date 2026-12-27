import io
p = "C:/Projects/Strata-3060Ti/tmp/wt-nemotron-1217/engine/src/nemotron/nemotron_gpu.cu"
s = io.open(p, encoding="utf-8").read()


def rep(old, new, cnt=1):
    global s
    c = s.count(old)
    assert c == cnt, (c, cnt, old[:90])
    s = s.replace(old, new)


# 1) Layer field
rep("""        // device-resident layer path: attn_norm (all layers), MoE gate + selection bias (MoE layers), F32 in VRAM
        float *norm = nullptr, *gate = nullptr, *gbias = nullptr;
    };""",
"""        // device-resident layer path: attn_norm (all layers), MoE gate + selection bias (MoE layers), F32 in VRAM
        float *norm = nullptr, *gate = nullptr, *gbias = nullptr;
        bool expert_pinned = false;   // the layer's expert tensors are registered host memory (direct H2D DMA)
    };""")

# 2) Impl fields: pin counter
rep("""    uint64_t hits = 0, misses = 0;""",
"""    uint64_t hits = 0, misses = 0;
    int pinned_moe_layers = 0;
    bool pin_mmap = true;""")

# 3) helper try_pin after upload_f32
rep("""    float* upload_f32(const TensorInfo& t) {
        if (t.type != 0) throw std::runtime_error("nemotron gpu: expected an F32 tensor, got " + t.name);
        void* p = nullptr;
        upload(&p, f->tensor_data(t), (size_t)t.elements() * sizeof(float));
        return reinterpret_cast<float*>(p);
    }""",
"""    float* upload_f32(const TensorInfo& t) {
        if (t.type != 0) throw std::runtime_error("nemotron gpu: expected an F32 tensor, got " + t.name);
        void* p = nullptr;
        upload(&p, f->tensor_data(t), (size_t)t.elements() * sizeof(float));
        return reinterpret_cast<float*>(p);
    }
    // register the tensor's mmap pages for direct H2D DMA (page-aligned span); false if the driver refuses
    bool try_pin(const TensorInfo& t) {
        if (!pin_mmap) return false;
        const uint8_t* p = f->tensor_data(t);
        const size_t rb = strata::quant::row_bytes((int)t.type, (int64_t)t.shape[0]);
        const size_t bytes = rb * (size_t)(t.elements() / t.shape[0]);
        const uintptr_t a = (uintptr_t)p;
        const uintptr_t p0 = a & ~(uintptr_t)4095;
        const size_t add = (size_t)(a - p0);
        const cudaError_t e = cudaHostRegister(reinterpret_cast<void*>(p0), add + bytes, cudaHostRegisterPortable);
        if (e != cudaSuccess) {
            (void)cudaGetLastError();
            return false;
        }
        return true;
    }""")

# 4) init: env + pin moe tensors
rep("""        I.layers.resize((size_t)g.n_trunk);
        int mamba_slot = 0, attn_slot = 0;""",
"""        if (const char* pm = std::getenv("STRATA_NEMOTRON_PIN_MMAP")) I.pin_mmap = std::atoi(pm) != 0;
        I.layers.resize((size_t)g.n_trunk);
        int mamba_slot = 0, attn_slot = 0;""")
rep("""            } else {
                L.gate = I.upload_f32(*lw.ffn_gate_inp);
                L.gbias = I.upload_f32(*lw.exp_probs_b);
                L.up_shexp = I.upload_mat(*lw.ffn_up_shexp);
                L.down_shexp = I.upload_mat(*lw.ffn_down_shexp);""",
"""            } else {
                L.gate = I.upload_f32(*lw.ffn_gate_inp);
                L.gbias = I.upload_f32(*lw.exp_probs_b);
                L.up_shexp = I.upload_mat(*lw.ffn_up_shexp);
                L.down_shexp = I.upload_mat(*lw.ffn_down_shexp);
                L.expert_pinned = I.try_pin(*lw.ffn_up_exps) && I.try_pin(*lw.ffn_down_exps);
                if (L.expert_pinned) ++I.pinned_moe_layers;""")

# 5) expert_slot: direct DMA when pinned
rep("""    uint8_t* dst = d_slots + (size_t)s * (size_t)slot_bytes;
    const int k = stage_next++ % kStage;
    cu(cudaEventSynchronize(stage_ev[k]), "stage wait");
    std::memcpy(h_stage[k], up, (size_t)ff * up_row);
    std::memcpy(h_stage[k] + (size_t)ff * up_row, dn, (size_t)e * dn_row);
    cu(cudaMemcpyAsync(dst, h_stage[k], (size_t)slot_bytes, cudaMemcpyHostToDevice, st), "slot h2d");
    cu(cudaEventRecord(stage_ev[k], st), "stage ev");""",
"""    uint8_t* dst = d_slots + (size_t)s * (size_t)slot_bytes;
    if (w->layers[(size_t)il].expert_pinned) {
        cu(cudaMemcpyAsync(dst, up, (size_t)ff * up_row, cudaMemcpyHostToDevice, st), "slot up h2d pin");
        cu(cudaMemcpyAsync(dst + (size_t)ff * up_row, dn, (size_t)e * dn_row, cudaMemcpyHostToDevice, st), "slot down h2d pin");
    } else {
        const int k = stage_next++ % kStage;
        cu(cudaEventSynchronize(stage_ev[k]), "stage wait");
        std::memcpy(h_stage[k], up, (size_t)ff * up_row);
        std::memcpy(h_stage[k] + (size_t)ff * up_row, dn, (size_t)e * dn_row);
        cu(cudaMemcpyAsync(dst, h_stage[k], (size_t)slot_bytes, cudaMemcpyHostToDevice, st), "slot h2d");
        cu(cudaEventRecord(stage_ev[k], st), "stage ev");
    }""")

# 6) vram_report: pinned layers
rep(""""gpu: dense %.1f MiB, kv %.1f MiB (max_ctx %lld), slots %lld x %.2f MiB = %.1f MiB; free at init %.0f MiB of %.0f MiB; hits %llu misses %llu",""",
""""gpu: dense %.1f MiB, kv %.1f MiB (max_ctx %lld), slots %lld x %.2f MiB = %.1f MiB; free at init %.0f MiB of %.0f MiB; hits %llu misses %llu; pinned moe layers %d",""")
rep("""                  I.slices_total_b / 1048576.0, (unsigned long long)I.hits, (unsigned long long)I.misses);""",
"""                  I.slices_total_b / 1048576.0, (unsigned long long)I.hits, (unsigned long long)I.misses,
                  I.pinned_moe_layers);""")

io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("mmap pin patched")
