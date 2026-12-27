import io
p = "C:/Projects/Strata-3060Ti/tmp/wt-nemotron-1217/engine/src/nemotron/"
h = io.open(p + "nemotron_gpu.hpp", encoding="utf-8").read()
old = "}  // namespace strata::nemotron"
assert h.count(old) == 1
if "gpu_microbench" not in h:
    h = h.replace(old, """/// Diagnostic micro-benchmark (--bench-gpu): mmvq ncols=1/8, quantize, H2D from pageable/pinned memory.
void gpu_microbench(const Geometry& g, const Weights& w, int iters);

}  // namespace strata::nemotron""")
    io.open(p + "nemotron_gpu.hpp", "w", encoding="utf-8", newline="\n").write(h)

c = io.open(p + "nemotron_gpu.cu", encoding="utf-8").read()
if "gpu_microbench" not in c:
    old = "}  // namespace strata::nemotron"
    assert c.count(old) == 1
    bench = r'''
// ---------------------------------------------------------------- diagnostic micro-benchmark (--bench-gpu)
void gpu_microbench(const Geometry& g, const Weights& w, int iters) {
    const GgufFile& f = *w.file;
    const LayerWeights* ml = nullptr;
    for (const auto& lw : w.layers) if (lw.is_moe) { ml = &lw; break; }
    if (!ml) return;
    const int64_t e = (int64_t)g.n_embd, ff = (int64_t)g.expert_ff;
    const int up_type = (int)ml->ffn_up_exps->type;
    const size_t up_rb = strata::quant::row_bytes(up_type, e);
    const size_t up_bytes = (size_t)ff * up_rb;
    cudaStream_t st = nullptr;
    cu(cudaStreamCreate(&st), "bench stream");
    void* d_up = nullptr;
    cu(cudaMalloc(&d_up, up_bytes), "d_up");
    cu(cudaMemcpy(d_up, f.tensor_data(*ml->ffn_up_exps), up_bytes, cudaMemcpyHostToDevice), "up copy");
    float* d_x = nullptr;
    cu(cudaMalloc(&d_x, (size_t)e * sizeof(float)), "d_x");
    {
        float* h_x = nullptr;
        cu(cudaHostAlloc((void**)&h_x, (size_t)e * sizeof(float), cudaHostAllocDefault), "h_x");
        for (int64_t i = 0; i < e; ++i) h_x[i] = (float)((i % 17) - 8) * 0.01f;
        cu(cudaMemcpy(d_x, h_x, (size_t)e * sizeof(float), cudaMemcpyHostToDevice), "x copy");
        cu(cudaFreeHost(h_x), "h_x");
    }
    void* d_xq = nullptr;
    cu(cudaMalloc(&d_xq, strata::kernels::native_q8_1_bytes((int)e, 1)), "d_xq1");
    void* d_xq8 = nullptr;
    cu(cudaMalloc(&d_xq8, strata::kernels::native_q8_1_bytes((int)e, 8)), "d_xq8");
    float* d_x8 = nullptr;
    cu(cudaMalloc(&d_x8, (size_t)8 * (size_t)e * sizeof(float)), "d_x8");
    for (int k = 0; k < 8; ++k)
        cu(cudaMemcpy(d_x8 + (size_t)k * (size_t)e, d_x, (size_t)e * sizeof(float), cudaMemcpyDeviceToDevice), "x8 col");
    strata::kernels::native_quantize_q8_1(d_x, d_xq, (int)e, 1, st);
    strata::kernels::native_quantize_q8_1(d_x8, d_xq8, (int)e, 8, st);
    float* d_y = nullptr;
    cu(cudaMalloc(&d_y, (size_t)8 * (size_t)e * sizeof(float)), "d_y");
    cu(cudaStreamSynchronize(st), "bench sync");
    cudaEvent_t a, b;
    cu(cudaEventCreate(&a), "ev a");
    cu(cudaEventCreate(&b), "ev b");
    auto report = [&](const char* what, double bytes_per_call) {
        float ms = 0;
        cu(cudaEventElapsedTime(&ms, a, b), "elapsed");
        const double us = ms * 1000.0 / iters;
        std::printf("bench %-10s: %8.1f us/call  %7.2f GB/s  (%.2f MB/call)\n", what, us, bytes_per_call / (us * 1e3), bytes_per_call / 1048576.0);
        std::fflush(stdout);
    };
    cu(cudaEventRecord(a, st), "ev");
    for (int i = 0; i < iters; ++i) strata::kernels::native_mmvq(up_type, d_up, d_xq, d_y, (int)e, (int)ff, 1, st);
    cu(cudaEventRecord(b, st), "ev");
    cu(cudaStreamSynchronize(st), "sync");
    report("mmvq1", (double)up_bytes);
    cu(cudaEventRecord(a, st), "ev");
    for (int i = 0; i < iters; ++i) strata::kernels::native_mmvq(up_type, d_up, d_xq8, d_y, (int)e, (int)ff, 8, st);
    cu(cudaEventRecord(b, st), "ev");
    cu(cudaStreamSynchronize(st), "sync");
    report("mmvq8", 8.0 * (double)up_bytes);
    cu(cudaEventRecord(a, st), "ev");
    for (int i = 0; i < iters; ++i) strata::kernels::native_quantize_q8_1(d_x, d_xq, (int)e, 1, st);
    cu(cudaEventRecord(b, st), "ev");
    cu(cudaStreamSynchronize(st), "sync");
    report("quant1", (double)e * 4.0);
    void* h_pin = nullptr;
    cu(cudaHostAlloc(&h_pin, up_bytes, cudaHostAllocDefault), "h_pin");
    std::memset(h_pin, 0, up_bytes);
    void* h_page = std::malloc(up_bytes);
    std::memset(h_page, 0, up_bytes);
    cu(cudaEventRecord(a, st), "ev");
    for (int i = 0; i < iters; ++i) cudaMemcpyAsync(d_up, h_page, up_bytes, cudaMemcpyHostToDevice, st);
    cu(cudaEventRecord(b, st), "ev");
    cu(cudaStreamSynchronize(st), "sync");
    report("h2d_page", (double)up_bytes);
    cu(cudaEventRecord(a, st), "ev");
    for (int i = 0; i < iters; ++i) cudaMemcpyAsync(d_up, h_pin, up_bytes, cudaMemcpyHostToDevice, st);
    cu(cudaEventRecord(b, st), "ev");
    cu(cudaStreamSynchronize(st), "sync");
    report("h2d_pin", (double)up_bytes);
    std::free(h_page);
    cu(cudaFreeHost(h_pin), "h_pin");
    cu(cudaEventDestroy(a), "ev");
    cu(cudaEventDestroy(b), "ev");
}
'''
    c = c.replace(old, bench + "\n}  // namespace strata::nemotron")
    io.open(p + "nemotron_gpu.cu", "w", encoding="utf-8", newline="\n").write(c)

m = io.open(p + "nemotron_main.cpp", encoding="utf-8").read()
if "--bench-gpu" not in m:
    old = "        if (serve_stdin) return run_serve(f, g, w, max_ctx, vram_frac);"
    assert m.count(old) == 1
    m = m.replace(old, "        if (bench_gpu) { gpu_microbench(g, w, 100); return 0; }\n" + old)
    old2 = "    bool serve_stdin = false;"
    assert m.count(old2) == 1
    m = m.replace(old2, old2 + "\n    bool bench_gpu = false;")
    old3 = '            else if (std::strcmp(a, "--serve") == 0) serve_stdin = true;'
    assert m.count(old3) == 1
    m = m.replace(old3, old3 + '\n            else if (std::strcmp(a, "--bench-gpu") == 0) bench_gpu = true;')
    io.open(p + "nemotron_main.cpp", "w", encoding="utf-8", newline="\n").write(m)
print("microbench patched")
