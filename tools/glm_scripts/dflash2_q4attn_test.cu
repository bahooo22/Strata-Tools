// dflash2_q4attn_test.cu - numerical check of kernels::df2_attention on the Qwen4 drafter geometry
// (nh=16, nkv=2) and on the Flash-Next one (nh=32, nkv=8), against a plain CPU reference.
// Build: nvcc -std=c++17 -arch=sm_86 -O2 -I <wt>/engine/include -I <wt>/engine/src/kernels/cuda \
//            dflash2_q4attn_test.cu <wt>/engine/src/kernels/cuda/dflash2.cu -o dflash2_q4attn_test.exe
#include "strata/kernels/dflash2.hpp"

#include <cuda_runtime.h>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <random>
#include <vector>

using namespace strata::kernels;

static float rnd(std::mt19937& g) {
    std::normal_distribution<float> d(0.f, 0.5f);
    return d(g);
}

static double run_case(int nh, int nkv, int s, int ring) {
    const int HD = 128, rows = kDf2Rows, window = 2048;
    const int gqa = nh / nkv, qgroups = gqa / 4;
    const int nctx = s < window - 1 ? s : window - 1;   // context keys visible before the block
    const int lo = s - nctx;
    std::mt19937 gen(1234 + nh * 100 + s);
    std::vector<float> q((size_t) rows * nh * HD), kr((size_t) nkv * ring * HD), vr((size_t) nkv * ring * HD),
        kb((size_t) rows * nkv * HD), vb((size_t) rows * nkv * HD);
    for (auto& x : q) x = rnd(gen);
    for (auto& x : kr) x = rnd(gen);
    for (auto& x : vr) x = rnd(gen);
    for (auto& x : kb) x = rnd(gen);
    for (auto& x : vb) x = rnd(gen);
    // context slots: slot j % ring holds context row j (positions lo..s-1)
    for (int j = lo; j < s; ++j)
        for (int h = 0; h < nkv; ++h)
            for (int d = 0; d < HD; ++d) {
                const size_t at = ((size_t) h * ring + (j % ring)) * HD + d;
                kr[at] = rnd(gen);
                vr[at] = rnd(gen);
            }
    // CPU reference (same semantics as the kernel comment)
    std::vector<double> ref((size_t) rows * nh * HD, 0.0);
    const double scale = 1.0 / std::sqrt((double) HD);
    for (int r = 0; r < rows; ++r) {
        const int pos = s + r;
        for (int h = 0; h < nh; ++h) {
            const int kvh = h / gqa;
            std::vector<double> sc;
            std::vector<std::pair<double, double>> kv;   // score, none - separate K/V lists
            std::vector<double> vv;
            const int j0 = std::max(lo, pos - window + 1);
            for (int j = j0; j < s; ++j) {
                const size_t at = ((size_t) kvh * ring + (j % ring)) * HD;
                double dot = 0;
                for (int d = 0; d < HD; ++d) dot += (double) q[((size_t) r * nh + h) * HD + d] * kr[at + d];
                sc.push_back(dot * scale);
                vv.push_back(vr[at + (size_t) 0]);
            }
            for (int b = 0; b < rows; ++b) {   // block keys of every block row
                const size_t at = ((size_t) b * nkv + kvh) * HD;
                double dot = 0;
                for (int d = 0; d < HD; ++d) dot += (double) q[((size_t) r * nh + h) * HD + d] * kb[at + d];
                sc.push_back(dot * scale);
                vv.push_back(vb[at + (size_t) 0]);
            }
            const int nk = (int) sc.size();
            double mx = -1e30;
            for (double v : sc) mx = std::max(mx, v);
            double sum = 0;
            for (auto& v : sc) { v = std::exp(v - mx); sum += v; }
            for (int k = 0; k < nk; ++k) {
                const double p = sc[k] / sum;
                if (k < s - j0) {
                    const int j = j0 + k;
                    const size_t at = ((size_t) kvh * ring + (j % ring)) * HD;
                    for (int d = 0; d < HD; ++d) ref[((size_t) r * nh + h) * HD + d] += p * vr[at + d];
                } else {
                    const int b = k - (s - j0);
                    const size_t at = ((size_t) b * nkv + kvh) * HD;
                    for (int d = 0; d < HD; ++d) ref[((size_t) r * nh + h) * HD + d] += p * vb[at + d];
                }
            }
        }
    }
    // GPU
    float *dq = nullptr, *dkr = nullptr, *dvr = nullptr, *dkb = nullptr, *dvb = nullptr, *dpart = nullptr, *dxd = nullptr;
    int32_t* dpos = nullptr;
    int8_t* dxq = nullptr;
    const size_t part_n = (size_t) qgroups * kDf2MaxChunks * nkv * 32 * 130;
    cudaMalloc(&dq, q.size() * 4); cudaMalloc(&dkr, kr.size() * 4); cudaMalloc(&dvr, vr.size() * 4);
    cudaMalloc(&dkb, kb.size() * 4); cudaMalloc(&dvb, vb.size() * 4); cudaMalloc(&dpart, part_n * 4);
    cudaMalloc(&dxq, (size_t) rows * nh * HD); cudaMalloc(&dxd, (size_t) rows * nh * HD / 32 * 4);
    cudaMalloc(&dpos, 4);
    cudaMemcpy(dq, q.data(), q.size() * 4, cudaMemcpyHostToDevice);
    cudaMemcpy(dkr, kr.data(), kr.size() * 4, cudaMemcpyHostToDevice);
    cudaMemcpy(dvr, vr.data(), vr.size() * 4, cudaMemcpyHostToDevice);
    cudaMemcpy(dkb, kb.data(), kb.size() * 4, cudaMemcpyHostToDevice);
    cudaMemcpy(dvb, vb.data(), vb.size() * 4, cudaMemcpyHostToDevice);
    cudaMemcpy(dpos, &s, 4, cudaMemcpyHostToDevice);
    cudaMemset(dpart, 0, part_n * 4);
    df2_attention(dq, dkr, dvr, dkb, dvb, dpos, ring, window, dpart, dxq, dxd, nullptr, nullptr, nullptr, nh, nkv);
    cudaDeviceSynchronize();
    std::vector<int8_t> xq((size_t) rows * nh * HD);
    std::vector<float> xd((size_t) rows * nh * HD / 32);
    cudaMemcpy(xq.data(), dxq, xq.size(), cudaMemcpyDeviceToHost);
    cudaMemcpy(xd.data(), dxd, xd.size() * 4, cudaMemcpyDeviceToHost);
    double max_abs = 0, max_rel = 0, ref_scale = 0;
    for (int r = 0; r < rows; ++r)
        for (int h = 0; h < nh; ++h)
            for (int d = 0; d < HD; ++d) {
                const size_t row = (size_t) r * nh * HD + (size_t) h * HD + d;
                const double got = (double) xq[row] * xd[row / 32];
                const double want = ref[row];
                const double e = std::fabs(got - want);
                max_abs = std::max(max_abs, e);
                ref_scale = std::max(ref_scale, std::fabs(want));
                if (std::fabs(want) > 1e-6) max_rel = std::max(max_rel, e / std::fabs(want));
            }
    cudaFree(dq); cudaFree(dkr); cudaFree(dvr); cudaFree(dkb); cudaFree(dvb); cudaFree(dpart);
    cudaFree(dxq); cudaFree(dxd); cudaFree(dpos);
    std::printf("nh=%2d nkv=%d s=%5d ring=%d: max|diff|=%.5f  max_rel=%.5f  (ref |o| up to %.3f)\n", nh, nkv, s, ring, max_abs, max_rel, ref_scale);
    return max_abs;
}

int main() {
    double worst = 0;
    for (int nh : {16, 32}) {
        const int nkv = nh / 4 * 2;   // 16->8? no: Qwen4 16/2, Flash-Next 32/8
        (void) nkv;
    }
    worst = std::max(worst, run_case(16, 2, 100, 2064));    // Qwen4 geometry, short context
    worst = std::max(worst, run_case(16, 2, 3000, 2064));   // Qwen4 geometry, windowed context
    worst = std::max(worst, run_case(32, 8, 100, 2064));    // Flash-Next geometry (regression check)
    worst = std::max(worst, run_case(32, 8, 3000, 2064));
    std::printf("worst max|diff| = %.5f -> %s\n", worst, worst < 0.05 ? "PASS" : "FAIL");
    return worst < 0.05 ? 0 : 1;
}
