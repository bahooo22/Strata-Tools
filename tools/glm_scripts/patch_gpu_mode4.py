import io
p = "C:/Projects/Strata-3060Ti/tmp/wt-nemotron-1217/engine/src/nemotron/nemotron_gpu.cu"
s = io.open(p, encoding="utf-8").read()
old = """    if (moe_mode == 2) {"""
new = """    if (moe_mode == 4) {
        // diagnostic: compare the gathered column 0 with the source column of token list_tok[0]
        std::vector<uint8_t> h1((size_t)colq, 0), h2((size_t)colq, 0);
        cu(cudaMemcpy(h1.data(), d_gxq, colq, cudaMemcpyDeviceToHost), "g1");
        cu(cudaMemcpy(h2.data(), (const uint8_t*)d_xqb + (size_t)list_tok[0] * colq, colq, cudaMemcpyDeviceToHost), "g2");
        size_t diff = 0;
        for (size_t i = 0; i < colq; ++i) if (h1[i] != h2[i]) ++diff;
        std::printf("gather check: tok0=%d diff=%zu of %zu; first %02x%02x vs %02x%02x\n", list_tok[0], diff, colq,
                    h1[0], h1[1], h2[0], h2[1]);
        std::fflush(stdout);
        return;
    }

    if (moe_mode == 2) {"""
assert s.count(old) == 1
s = s.replace(old, new)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("mode 4 added")
