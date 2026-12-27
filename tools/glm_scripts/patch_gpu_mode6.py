import io
p = "C:/Projects/Strata-3060Ti/tmp/wt-nemotron-1217/engine/src/nemotron/nemotron_gpu.cu"
s = io.open(p, encoding="utf-8").read()

# keep the old position of every pair so the grouped result can be compared with the per-token one
old = """                const size_t dst = (size_t)off_ex[ex] + (size_t)fill[ex]++;
                list_tok[dst] = (int)i;
                list_w[dst] = w_host_b[p];"""
new = """                const size_t dst = (size_t)off_ex[ex] + (size_t)fill[ex]++;
                list_tok[dst] = (int)i;
                list_w[dst] = w_host_b[p];
                old_pos[dst] = (int)p;"""
assert s.count(old) == 1
s = s.replace(old, new)

rep2 = """    std::vector<int> cnt_ex, off_ex, list_tok;"""
new2 = """    std::vector<int> cnt_ex, off_ex, list_tok, old_pos;"""
assert s.count(rep2) == 1
s = s.replace(rep2, new2)

rep3 = """            I.list_tok.assign(pairs, 0);"""
new3 = """            I.list_tok.assign(pairs, 0);
            I.old_pos.assign(pairs, 0);"""
assert s.count(rep3) == 1
s = s.replace(rep3, new3)

# mode 6: compute both ways and compare
old6 = """    if (moe_mode == 5) {"""
new6 = """    if (moe_mode == 6) {
        // diagnostic: the per-token expert outputs (d_moeb) against the grouped ones (d_ge), pair by pair
        const size_t up_rb1 = strata::quant::row_bytes((int)lw.ffn_up_exps->type, e);
        for (int64_t r = 0; r < pairs; ++r) {
            const int64_t ex = idx_host_b[(size_t)r];
            const int sl = expert_slot(il, (int)ex);
            const uint8_t* slot = d_slots + (size_t)sl * (size_t)slot_bytes;
            const uint8_t* dn_ptr = slot + (size_t)ff * up_rb1;
            strata::kernels::native_mmvq((int)lw.ffn_up_exps->type, slot, (const uint8_t*)d_xqb + (size_t)(r / used) * colq,
                                         d_ff, (int)e, (int)ff, 1, st);
            k_relu_sqr_quantize_q8_1<<<(unsigned)((ff + 255) / 256), 256, 0, st>>>(d_ff, reinterpret_cast<NemQ81*>(d_xq2), (int)ff);
            strata::kernels::native_mmvq((int)lw.ffn_down_exps->type, dn_ptr, d_xq2,
                                         d_moeb + (size_t)r * (size_t)e, (int)ff, (int)e, 1, st);
        }
        for (int64_t ex = 0; ex < n_exp; ++ex) {
            const int64_t k = cnt_ex[(size_t)ex];
            if (k == 0) continue;
            const int64_t off = off_ex[(size_t)ex];
            const int sl = expert_slot(il, (int)ex);
            const uint8_t* slot = d_slots + (size_t)sl * (size_t)slot_bytes;
            const uint8_t* dn_ptr = slot + (size_t)ff * up_rb1;
            strata::kernels::native_mmvq((int)lw.ffn_up_exps->type, slot, d_gxq + (size_t)off * colq,
                                         d_gff + (size_t)off * (size_t)ff, (int)e, (int)ff, 1, st);
            k_relu_sqr_quantize_q8_1<<<(unsigned)(((size_t)k * (size_t)ff + 255) / 256), 256, 0, st>>>(
                d_gff + (size_t)off * (size_t)ff, reinterpret_cast<NemQ81*>(d_gxq2 + (size_t)off * colq2), (int)(k * ff));
            strata::kernels::native_mmvq((int)lw.ffn_down_exps->type, dn_ptr, d_gxq2 + (size_t)off * colq2,
                                         d_ge + (size_t)off * (size_t)e, (int)ff, (int)e, 1, st);
        }
        std::vector<float> ha((size_t)pairs * (size_t)e, 0.0f), hb((size_t)pairs * (size_t)e, 0.0f);
        cu(cudaMemcpy(ha.data(), d_moeb, ha.size() * sizeof(float), cudaMemcpyDeviceToHost), "a1");
        cu(cudaMemcpy(hb.data(), d_ge, hb.size() * sizeof(float), cudaMemcpyDeviceToHost), "b1");
        double maxd = 0.0;
        size_t arg = 0;
        for (size_t r = 0; r < (size_t)pairs; ++r) {
            const size_t src = (size_t)old_pos[r];
            for (size_t c = 0; c < (size_t)e; ++c) {
                const double d = std::fabs((double)ha[src * (size_t)e + c] - (double)hb[r * (size_t)e + c]);
                if (d > maxd) { maxd = d; arg = r * (size_t)e + c; }
            }
        }
        std::printf("diag6: maxdiff=%g at pair=%zu col=%zu (a=%g b=%g)", maxd, arg / (size_t)e, arg % (size_t)e,
                    ha[arg], hb[arg]);
        std::printf("\n");
        std::fflush(stdout);
        return;
    }

    if (moe_mode == 5) {"""
assert s.count(old6) == 1
s = s.replace(old6, new6)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("mode 6 added")
