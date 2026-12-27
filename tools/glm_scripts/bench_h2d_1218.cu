// Прямая мера двух пределов подкачки экспертных слотов на стенде 3060 Ti: пропускной способности
// хост-копирования из mmap-области GGUF в закрепленную память и скорости H2D DMA с закрепленного
// буфера, по отдельности и в перекрытии. Нужна потому, что профиль движка даёт лишь доли ожидания
// внутри одного прогона, а руки STRATA_NEMOTRON_PREFETCH=16/32 не изменили PP (922.5 -> 919.7 ->
// 917.9 tok/s) - то есть глубина очереди не является ограничителем, и надо найти настоящий.
//
// сборка: nvcc -O2 -std=c++17 bench_h2d_1218.cu -o E:/tmp/bench_h2d_1218.exe
// запуск: E:/tmp/bench_h2d_1218.exe <gguf> [offset_GiB] [mebibytes_per_pass] [passes]
#include <windows.h>
#include <cuda_runtime.h>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <string>
#include <thread>
#include <vector>

static double now_s() {
    return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count();
}

// копирует [src, src+bytes) в dst nthreads потоками, каждый своим contiguous-участком
static void par_copy(uint8_t* dst, const uint8_t* src, size_t bytes, int nthreads) {
    std::vector<std::thread> th;
    th.reserve((size_t)nthreads);
    const size_t chunk = ((bytes + (size_t)nthreads - 1) / (size_t)nthreads + 4095) & ~(size_t)4095;
    for (int t = 0; t < nthreads; ++t) {
        const size_t off = (size_t)t * chunk;
        if (off >= bytes) break;
        const size_t len = std::min(bytes - off, chunk);
        th.emplace_back([dst, src, off, len] { std::memcpy(dst + off, src + off, len); });
    }
    for (auto& x : th) x.join();
}

int main(int argc, char** argv) {
    const char* path = argc > 1 ? argv[1]
        : "D:\\Strata\\models\\mradermacher\\ThinkingCap-Nemotron-3.5-Lightning-30B-A3B-abliterated.i1-IQ4_XS.gguf";
    const size_t gib = 1024ull * 1024ull * 1024ull;
    const size_t off0 = (argc > 2 ? (size_t)std::atoll(argv[2]) : 2) * gib;
    const size_t pass_mb = (argc > 3 ? (size_t)std::atoll(argv[3]) : 1024);
    const int passes = argc > 4 ? std::atoi(argv[4]) : 4;
    const size_t bytes = pass_mb * 1024ull * 1024ull;

    const HANDLE hf = CreateFileA(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, nullptr,
                                  OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (hf == INVALID_HANDLE_VALUE) { std::printf("open failed %lu\n", GetLastError()); return 1; }
    const HANDLE hm = CreateFileMappingA(hf, nullptr, PAGE_WRITECOPY, 0, 0, nullptr);
    const void* base = MapViewOfFile(hm, FILE_MAP_COPY, 0, 0, 0);
    if (!base) { std::printf("map failed %lu\n", GetLastError()); return 1; }
    uint8_t* file = (uint8_t*)base + off0;   // старт в середине файла: страницы ещё не тронуты

    uint8_t* pin = nullptr;
    if (cudaHostAlloc((void**)&pin, bytes, cudaHostAllocDefault) != cudaSuccess) {
        std::printf("cudaHostAlloc(%zu MiB) failed\n", bytes / 1024 / 1024);
        return 1;
    }
    uint8_t* dev = nullptr;
    if (cudaMalloc((void**)&dev, bytes) != cudaSuccess) { std::printf("cudaMalloc failed\n"); return 1; }
    cudaStream_t st;
    cudaStreamCreateWithFlags(&st, cudaStreamNonBlocking);
    cudaEvent_t ea, eb;
    cudaEventCreate(&ea);
    cudaEventCreate(&eb);

    // прогрев: первый проход читает свежие страницы (ошибки страниц), он не считается ни в одной мере
    par_copy(pin, file, bytes, 4);

    std::printf("h2d bench: файл %s offset %llu GiB, объём прохода %llu MiB, проходов %d\n",
                path, (unsigned long long)(off0 / gib), (unsigned long long)(bytes / 1024 / 1024), passes);

    for (const int nt : {1, 2, 4, 8, 12}) {
        double best = 0.0;
        for (int p = 0; p < passes; ++p) {
            const double t0 = now_s();
            par_copy(pin, file + (size_t)p * 256ull * 1024ull * 1024ull, bytes, nt);
            const double dt = now_s() - t0;
            best = best == 0.0 || dt < best ? dt : best;
        }
        std::printf("  memcpy %2d потока(ов): %6.2f GiB/s\n", nt, (double)bytes / best / (double)(1024ull * 1024ull * 1024ull));
    }

    for (const size_t blk : {5ull * 1024 * 1024, 64ull * 1024 * 1024, bytes}) {
        cudaEventRecord(ea, st);
        for (int p = 0; p < passes; ++p)
            cudaMemcpyAsync(dev, pin, blk, cudaMemcpyHostToDevice, st);
        cudaEventRecord(eb, st);
        cudaEventSynchronize(eb);
        float ms = 0.0f;
        cudaEventElapsedTime(&ms, ea, eb);
        std::printf("  h2d pinned блоками %6.1f MiB: %6.2f GiB/s\n", (double)blk / 1048576.0,
                    (double)(blk * (size_t)passes) / (ms / 1000.0) / (double)(1024ull * 1024ull * 1024ull));
    }

    // кольцевой конвейер как в движке: nthreads копировщиков наполняют ring буферов, река забирает их DMA
    const int kStage = 64;
    std::vector<uint8_t*> ring((size_t)kStage);
    std::vector<cudaEvent_t> ev((size_t)kStage);
    const size_t slot = 5ull * 1024 * 1024 + 362 * 1024;   // 5.35 MiB - размер экспертного слота
    for (int k = 0; k < kStage; ++k) {
        cudaHostAlloc((void**)&ring[k], slot, cudaHostAllocDefault);
        cudaEventCreateWithFlags(&ev[k], cudaEventDisableTiming);
    }
    for (const int nt : {4, 8}) {
        const long total = (long)(bytes / slot) * passes;
        cudaEventRecord(ea, st);
        std::atomic<long> next{0};
        auto pump = [&](int t) {
            for (long i = t; i < total; i += nt) {
                const int k = (int)(i % kStage);
                cudaEventSynchronize(ev[k]);                       // буфер освободился после своего DMA
                par_copy(ring[k], file + (size_t)(i % 2048) * slot, slot, 1);
                cudaMemcpyAsync(dev, ring[k], slot, cudaMemcpyHostToDevice, st);
                cudaEventRecord(ev[k], st);
            }
        };
        // главный поток публикует, как slot_publish: один рабочий на эксперт, распараллеливание по экспертам
        std::vector<std::thread> th;
        for (int t = 0; t < nt; ++t) th.emplace_back(pump, t);
        for (auto& x : th) x.join();
        cudaEventRecord(eb, st);
        cudaEventSynchronize(eb);
        float ms = 0.0f;
        cudaEventElapsedTime(&ms, ea, eb);
        std::printf("  конвейер ring=%d, %d потока(а) по эксперту: %6.2f GiB/s (%d слотов за %5.0f мс)\n",
                    kStage, nt, (double)(slot * (size_t)total) / (ms / 1000.0) / (double)(1024ull * 1024ull * 1024ull),
                    (int)total, ms);
    }
    for (int k = 0; k < kStage; ++k) { cudaFreeHost(ring[(size_t)k]); cudaEventDestroy(ev[(size_t)k]); }
    std::fflush(stdout);
    return 0;
}
