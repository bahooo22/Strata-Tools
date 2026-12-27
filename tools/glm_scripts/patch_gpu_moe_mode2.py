import io
p = "C:/Projects/Strata-3060Ti/tmp/wt-nemotron-1217/engine/src/nemotron/nemotron_gpu.cu"
s = io.open(p, encoding="utf-8").read()

# insert a diagnostic mode 2 into the grouped moe: the old per-pair math over the gathered columns,
# so that the gather / weights / scatter can be told apart from the grouped GEMM
old = """    const size_t colq = (size_t)(e / 32) * 36;
    const size_t colq2 = (size_t)(ff / 32) * 36;
    k_gather_cols<<<dim3((unsigned)((colq + 255) / 256), (unsigned)pairs), 256, 0, st>>>((const uint8_t*)d_xqb, d_gxq, d_list_tok, (int)pairs, (int)colq);
"""
new = """    const size_t colq = (size_t)(e / 32) * 36;
    const size_t colq2 = (size_t)(ff / 32) * 36;
    k_gather_cols<<<dim3((unsigned)((colq + 255) / 256), (unsigned)pairs), 256, 0, st>>>((const uint8_t*)d_xqb, d_gxq, d_list_tok, (int)pairs, (int)colq);

    if (moe_mode == 2) {
        // diagnostic: the old per-pair math, but over the gathered columns and with the grouped scatter
        const size_t up_rb0 = strata::quant::row_bytes((int)lw.ffn_up_exps->type, e);
        for (int64_t r = 0; r < pairs; ++r) {
            const int64_t ex = idx_host_b[(size_t)r];
            const int sl = expert_slot(il, (int)ex);
            const uint8_t* slot = d_slots + (size_t)sl * (size_t)slot_bytes;
            const uint8_t* dn_ptr = slot + (size_t)ff * up_rb0;
            strata::kernels::native_mmvq((int)lw.ffn_up_exps->type, slot, d_gxq + (size_t)r * colq,
                                         d_ff, (int)e, (int)ff, 1, st);
            k_relu_sqr_quantize_q8_1<<<(unsigned)((ff + 255) / 256), 256, 0, st>>>(d_ff, reinterpret_cast<NemQ81*>(d_xq2), (int)ff);
            strata::kernels::native_mmvq((int)lw.ffn_down_exps->type, dn_ptr, d_xq2,
                                         d_moeb + (size_t)r * (size_t)e, (int)ff, (int)e, 1, st);
        }
        k_moe_accum_b<<<dim3((unsigned)((e + 255) / 256), (unsigned)n), 256, 0, st>>>(d_moesb, d_moeb, d_wb, d_xb, (int)used, (int)e);
        return;
    }
"""
assert s.count(old) == 1
s = s.replace(old, new)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("mode 2 added")
