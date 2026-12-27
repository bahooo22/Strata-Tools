import io
p = "C:/Projects/Strata-3060Ti/tmp/wt-nemotron-1217/engine/src/nemotron/nemotron_gpu.cu"
s = io.open(p, encoding="utf-8").read()
old = """    if (moe_mode == 4) {"""
new = """    if (moe_mode == 5) {
        // diagnostic: idx/w copies against the device buffers
        std::vector<int> h_idx((size_t)pairs, -1);
        std::vector<float> h_w((size_t)pairs, -1.0f);
        cu(cudaMemcpy(h_idx.data(), d_idxb, (size_t)pairs * sizeof(int), cudaMemcpyDeviceToHost), "i1");
        cu(cudaMemcpy(h_w.data(), d_wb, (size_t)pairs * sizeof(float), cudaMemcpyDeviceToHost), "w1");
        size_t di = 0, dw = 0;
        for (int64_t r = 0; r < pairs; ++r) {
            if (h_idx[(size_t)r] != idx_host_b[(size_t)r]) ++di;
            if (h_w[(size_t)r] != w_host_b[(size_t)r]) ++dw;
        }
        std::printf("diag5: idx diff=%zu w diff=%zu of %lld; idx[0..3]=", di, dw, (long long)pairs);
        for (int k = 0; k < 4 && k < pairs; ++k) std::printf(" %d", idx_host_b[(size_t)k]);
        std::printf(" | w[0..3]=");
        for (int k = 0; k < 4 && k < pairs; ++k) std::printf(" %.4f", w_host_b[(size_t)k]);
        std::printf("\n");
        std::fflush(stdout);
        return;
    }

    if (moe_mode == 4) {"""
assert s.count(old) == 1
s = s.replace(old, new)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("mode 5 added")
