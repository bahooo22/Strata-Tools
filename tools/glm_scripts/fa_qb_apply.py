# fa_qb_apply.py -- готовит опыт "квантованный B-операнд в FA" (pp) для главной.
#
# Идея: FA (q36_fa.cuh) читает K/V из fp16-стенда k16/v16, который k_kv_f16_kv заполняет каждый чанк
# из квантованного кэша. FDEC (q36_engine.cu:505-545) умеет брать коды q8/q4 прямо из кэша. Здесь то же
# самое переносится в FA: две загрузки слайса (K и V) вместо uint4 из k16/v16 распаковывают коды блока
# и домножают на fp16-масштаб этого блока, всё остальное ядро остаётся байт-в-байт рабочим FA.
#
# Modes:
#   --check            (по умолчанию) только проверить якоря в дереве и показать, что будет изменено
#   --emit FILE        сгенерировать q36_fa_qb.cuh в FILE (вне дерева; для ревью)
#   --apply            записать q36_fa_qb.cuh в дерево и внести правки в q36_engine.cu (требует --yes)
#   --selftest         прогнать преобразование на реальном файле и проверить маркеры в результате, ничего не пиша
import argparse
import io
import os
import re
import sys

ENGINE = r"C:\Projects\Strata-3060Ti\engine"
FA_CUH = os.path.join(ENGINE, "engine", "src", "qwen35", "q36_fa.cuh")
QB_CUH = os.path.join(ENGINE, "engine", "src", "qwen35", "q36_fa_qb.cuh")
ENGINE_CU = os.path.join(ENGINE, "engine", "src", "qwen35", "q36_engine.cu")

K_SIG = "template <int Qs, int Slice, int Threads = Cfg<Qs, Slice>::Threads>\n__global__ void __launch_bounds__(Threads) k_fa_prefill(const Args a) {"
K_END = "\n// The tiles the pilot instantiates"

# якоря двух загрузок слайса (K и V) -- по уникальной строке объявления uint4
K_LOAD_ANCHOR = """            uint4 kv0 = make_uint4(0, 0, 0, 0);
            if (r < ncol)
                kv0 = __ldg(reinterpret_cast<const uint4*>(
                    a.K + (size_t) (c0 + r) * a.HD + c8 + (size_t) kvh * a.stride_kv_h));"""
K_LOAD_NEW = """            uint4 kv0 = make_uint4(0, 0, 0, 0);
            if (r < ncol)                                       // QB: коды q8/q4 из кэша, масштаб блока вшит в half
                kv0 = qb_unpack<TD>(qb_row(a, kvh, c0 + r, a.Kq), qb_blk(c8), qb_inb(c8));"""
V_LOAD_ANCHOR = """            uint4 vv = make_uint4(0, 0, 0, 0);
            if (r < ncol)
                vv = __ldg(reinterpret_cast<const uint4*>(
                    a.V + (size_t) (c0 + r) * a.HD + c8 + (size_t) kvh * a.stride_kv_h));"""
V_LOAD_NEW = """            uint4 vv = make_uint4(0, 0, 0, 0);
            if (r < ncol)                                       // QB: коды q8/q4 из кэша, масштаб блока вшит в half
                vv = qb_unpack<TD>(qb_row(a, kvh, c0 + r, a.Vq), qb_blk(c8), qb_inb(c8));"""

# правки движка: якорь -> замена (подстроки, count==1)
EDITS = [
    ("include",
     '#include "q36_fa.cuh"',
     '#include "q36_fa.cuh"\n#include "q36_fa_qb.cuh"          // QB: prompt attention с квантованным B-операндом'),
    ("field",
     "    int fa_tile = 0;",
     "    int fa_tile = 0;\n    int fa_qb = 0;   // QB: 0 = fp16-стенд (нынешний путь), 1 = коды q8/q4 прямо в FA"),
    ("knob",
     '        fa_tile = knob("--fa-tile", "STRATA_Q36_FA_TILE", cli_fa_tile, 0, 6, 0, knob_lines).value;',
     '        fa_tile = knob("--fa-tile", "STRATA_Q36_FA_TILE", cli_fa_tile, 0, 6, 0, knob_lines).value;\n'
     '        fa_qb = knob("--fa-qb", "STRATA_Q36_FA_QB", kKnobUnset, 0, 1, 0, knob_lines).value;'),
    ("expand",
     "                if (kv_type != KV_F32) {\n                    const int64_t nkv = (int64_t) HKV * P * HD;",
     "                auto expand_kv = [&] {   // QB: вызывается только когда fp16-операнды действительно нужны\n"
     "                if (kv_type != KV_F32) {\n                    const int64_t nkv = (int64_t) HKV * P * HD;"),
    ("expand_end",
     "                    k_kv_f16<<<grid1((int64_t) HKV * P * HD), kThreads, 0, st>>>(kc[li], vc[li], k16, v16, ctx, P, HD, HKV);\n                }",
     "                    k_kv_f16<<<grid1((int64_t) HKV * P * HD), kThreads, 0, st>>>(kc[li], vc[li], k16, v16, ctx, P, HD, HKV);\n"
     "                }\n                };\n"
     "                const bool qb_on = fa_qb != 0 && !fa_check && (kv_type == KV_Q8 || kv_type == KV_Q4) &&\n"
     "                                   (fa_layer == -2 || fa_layer == (int) li);\n"
     "                if (qb_on) {\n"
     "                    qb_td = kv_type == KV_Q8 ? q36faqb::kQ8 : q36faqb::kQ4;\n"
     "                    qb_rowb = (size_t) (HD / 32) * kv_block_bytes(kv_type);\n"
     "                } else {\n"
     "                    expand_kv();\n"
     "                }"),
    ("launch",
     "                const bool fa_ok = fa_want && q36fa::q36_fa_shape(fa_var, T, HKV, &fa_shape) &&\n"
     "                                   q36fa::q36_fa_launch(fa_shape.grid, fa_shape.block, st, q16, k16, v16, att, T, P,\n"
     "                                                        (int) p0, H, HKV, HD, ctx, 1.0f / sqrtf((float) HD), fa_var, fa_prof);",
     "                const bool fa_ok = fa_want && q36fa::q36_fa_shape(fa_var, T, HKV, &fa_shape) &&\n"
     "                                   (qb_on ? q36faqb::q36_fa_qb_launch(fa_shape.grid, fa_shape.block, st, q16,\n"
     "                                                                     kq[li], vq[li], qb_rowb, ctx, qb_td, att, T, P,\n"
     "                                                                     (int) p0, H, HKV, HD, 1.0f / sqrtf((float) HD),\n"
     "                                                                     fa_var, fa_prof)\n"
     "                                          : q36fa::q36_fa_launch(fa_shape.grid, fa_shape.block, st, q16, k16, v16, att, T, P,\n"
     "                                                        (int) p0, H, HKV, HD, ctx, 1.0f / sqrtf((float) HD), fa_var, fa_prof));"),
    ("fallback",
     "                if (fa_ok && std::getenv(\"STRATA_Q36_FA_LOG\"))",
     "                if (qb_on && !fa_ok) expand_kv();   // QB: откат на cuBLAS читает стенд, который мы пропустили\n"
     "                if (fa_ok && std::getenv(\"STRATA_Q36_FA_LOG\"))"),
    ("locals",
     "                const int G = H / HKV;\n                const float one = 1.0f, zero = 0.0f;",
     "                const int G = H / HKV;\n                const float one = 1.0f, zero = 0.0f;\n"
     "                int qb_td = q36faqb::kQ8;                 // QB: только когда qb_on\n"
     "                size_t qb_rowb = 0;"),
]

PRELUDE = """// src/qwen35/q36_fa_qb.cuh - FA с квантованным B-операндом (опыт, не по умолчанию).
//
// Сгенерировано glm/scripts/fa_qb_apply.py из q36_fa.cuh: ядро ниже - копия k_fa_prefill, в которой заменены
// ровно две загрузки слайса (K и V). Всё остальное - online-softmax, MMA, эпилог - байт-в-байт рабочий FA,
// чтобы опыт не мог сломать уже отлаженный путь. Включается STRATA_Q36_FA_QB=1 (движок: fa_qb), только при
// kv_type = q8_0 или q4_0 и только когда FA и так выбран для слоя; иначе движок, как сегодня, сначала
// раскрывает k16/v16 (expand_kv) и идёт прежним путём.
//
// Что читается вместо fp16-стенда: строка квантованного кэша того же вида, что разбирает k_kv_f16_kv
// (q36_engine.cu:977-988): (HD/32) блоков, масштаб блока - fp16 в начале строки, коды - kv_code_step байт
// на блок (q8: 8 x 32 int8, q4: 8 x 16 Б нибблов). Распаковка повторяет арифметику FDEC
// (q36_engine.cu:512-535): magic 1152 для int8, magic 1032 для нибблов.
//
// Отличие от FDEC, и оно сознательное: FDEC держит fp32-аккумулятор на блок из 32 значений и домножает
// частичную сумму уже в fp32 (q36_engine.cu:663-666). Здесь масштаб блока вшивается в half на этапе
// распаковки, поэтому цикл по head_dim остаётся нетронутым. Цена - произведение округляется до fp16;
// мерить это обязана приёмка (STRATA_Q36_FA_CHECK против cuBLAS даёт ту же fp16-раскладку, поэтому сверять
// надо сходом perplexity/KL, а не CHECK'ом). Если точность не устроит - вариант B: сгруппировать k-цикл
// по блокам 32 и масштабировать частичные суммы, как в FDEC; он в этот файл не входит.
//
// Выгода по трафику: строка ключа вместо 512 Б fp16 читает 272 Б (q8) или 144 Б (q4); выгода по памяти
// на этапе 1 НЕ появляется - k16/v16 по-прежнему аллоцируются, потому что на них опираются откат cuBLAS
// и CHECK. Стенд перестаёт нужен только вместе с гарантией, что FA выбран для всех слоёв и не сможет
// молча отказаться (этап 2, см. отчёт).
#pragma once

#include "q36_fa.cuh"

#include <cuda_fp16.h>
#include <cuda_runtime.h>
#include <cstdint>

namespace q36faqb {

using namespace q36fa;

enum { kQ8 = 0, kQ4 = 1 };

/// Аргументы копии ядра: те же имена, что в q36fa::Args, плюс квантованный источник K/V. Поля K/V и
/// stride_kv_h из Args здесь нет - их заменяют Kq/Vq/rowb/ctx/td, и в теле ядра трогать их негде.
struct ArgsQ {
    const __half* Q;            // q16
    const uint8_t* Kq;          // kq[li]: строки ключей, rowb байт, ctx строк на kv-голову
    const uint8_t* Vq;          // vq[li]
    float* O;                   // att
    size_t rowb;                // (HD / 32) * kv_block_bytes(kv_type): q8 = 272, q4 = 144
    int ctx;                    // строк в голове кэша
    int td;                     // kQ8 / kQ4
    int T;                      // query rows of this sub-chunk
    int P;                      // p0 + T: the visible prefix
    int p0;                     // absolute position of sub-chunk row 0
    int H;                      // query heads
    int HD;                     // head_dim
    int stride_q_t;             // H * HD
    float scale;                // 1 / sqrt(HD)
    unsigned long long* prof;   // [5] фазовых счётчиков, nullptr в обычном прогоне
};

__device__ __forceinline__ uint32_t qb_i8pair(uint32_t w, uint32_t sel) {
    uint32_t x = __byte_perm(w, 0x64646464u, sel);
    half2 h = __hsub2(*reinterpret_cast<half2*>(&x), __float2half2_rn(1152.0f));
    return *reinterpret_cast<uint32_t*>(&h);
}
__device__ __forceinline__ uint32_t qb_nib_pair(uint32_t x, uint32_t sel) {
    uint32_t h = __byte_perm(x, 0x64646464u, sel);
    half2 v = __hsub2(*reinterpret_cast<half2*>(&h), __float2half2_rn(1032.0f));
    return *reinterpret_cast<uint32_t*>(&v);
}
__device__ __forceinline__ uint32_t qb_mul2(uint32_t x, half2 s) {
    half2 h = __hmul2(*reinterpret_cast<half2*>(&x), s);
    return *reinterpret_cast<uint32_t*>(&h);
}

/// Начало строки ключа (kvh, key) в буфере кэша; шаг строки - rowb, не HD.
__device__ __forceinline__ const uint8_t* qb_row(const ArgsQ& a, int kvh, int key, const uint8_t* buf) {
    return buf + ((size_t) kvh * a.ctx + (size_t) key) * a.rowb;
}
__device__ __forceinline__ int qb_blk(int c8) { return c8 >> 5; }
__device__ __forceinline__ int qb_inb(int c8) { return c8 & 31; }

/// 8 значений head_dim -> uint4 из 8 half, уже умноженных на fp16-масштаб своего блока из 32 значений.
/// TD = 0: q8_0 (32 int8 на блок), TD = 1: q4_0 (16 Б нибблов на блок, код 2b в младшем ниббле).
/// Смещение внутри блока кратно 8 значений, поэтому загрузка выровнена: 8 Б для q8, 4 Б для q4.
template <int TD>
__device__ __forceinline__ uint4 qb_unpack(const uint8_t* row, int blk, int inb) {
    const half sc = __ushort_as_half(*reinterpret_cast<const unsigned short*>(row + (size_t) blk * 2));
    const half2 s2 = __half2half2(sc);
    uint32_t p0, p1, p2, p3;
    if (TD == 0) {
        // int8-код со знаком: magic 1152 отнимает 128, поэтому байт сначала смещается в [0, 255] (FDEC, :748)
        const uint8_t* codes = row + 16 + (size_t) blk * 32 + (size_t) inb;
        const uint2 w = __ldg(reinterpret_cast<const uint2*>(codes));
        p0 = qb_i8pair(w.x ^ 0x80808080u, 0x4140u);
        p1 = qb_i8pair(w.x ^ 0x80808080u, 0x4342u);
        p2 = qb_i8pair(w.y ^ 0x80808080u, 0x4140u);
        p3 = qb_i8pair(w.y ^ 0x80808080u, 0x4342u);
    } else {
        // q4_0: байт = коды 2b (младший ниббл) и 2b+1 (старший); 0x5140/0x7362 разбирают 4 байта в два слова
        // по 4 кода - те же селекторы, что в FDEC (q36_engine.cu:759)
        const uint8_t* codes = row + 16 + (size_t) blk * 16 + (size_t) (inb >> 1);
        const uint32_t x = __ldg(reinterpret_cast<const uint32_t*>(codes));
        const uint32_t lo = x & 0x0f0f0f0fu, hi = (x >> 4) & 0x0f0f0f0fu;
        const uint32_t c01 = __byte_perm(lo, hi, 0x5140u), c23 = __byte_perm(lo, hi, 0x7362u);
        p0 = qb_nib_pair(c01, 0x4140u);
        p1 = qb_nib_pair(c01, 0x4342u);
        p2 = qb_nib_pair(c23, 0x4140u);
        p3 = qb_nib_pair(c23, 0x4342u);
    }
    uint4 out;
    out.x = qb_mul2(p0, s2);
    out.y = qb_mul2(p1, s2);
    out.z = qb_mul2(p2, s2);
    out.w = qb_mul2(p3, s2);
    return out;
}

"""

POSTLUDE = """
// Диспетчер варианта x td. Instantiations: 7 тайлов x 2 типа = 14 ядер; время сборки растёт пропорционально.
template <int Qs, int Slice>
inline bool launch_sel(cudaStream_t st, const ArgsQ& a, int T, int HKV, const Shape& sh) {
    return a.td == kQ4 ? launch_one<Qs, Slice, kQ4>(st, a, T, HKV, sh)
                       : launch_one<Qs, Slice, kQ8>(st, a, T, HKV, sh);
}

inline bool q36_fa_qb_launch(dim3 grid, dim3 block, cudaStream_t st, const __half* Q, const uint8_t* Kq,
                             const uint8_t* Vq, size_t rowb, int ctx, int td, float* O, int T, int P, int p0,
                             int H, int HKV, int HD, float scale, Variant v, unsigned long long* prof) {
    if (!q36_fa_available() || !q36_fa_geometry(H, HKV, HD)) return false;
    if (P <= 0 || P > ctx) return false;
    if (HD != kHD || (td != kQ8 && td != kQ4)) return false;
    Shape sh;
    if (!q36_fa_shape(v, T, HKV, &sh)) return false;
    sh.grid = grid;
    sh.block = block;
    ArgsQ a;
    a.Q = Q; a.Kq = Kq; a.Vq = Vq; a.O = O; a.rowb = rowb; a.ctx = ctx; a.td = td;
    a.T = T; a.P = P; a.p0 = p0; a.H = H; a.HD = HD; a.stride_q_t = H * HD; a.scale = scale; a.prof = prof;
    switch (v) {
    case k8x32: return launch_sel<8, 32>(st, a, T, HKV, sh);
    case k4x64: return launch_sel<4, 64>(st, a, T, HKV, sh);
    case k8x64: return launch_sel<8, 64>(st, a, T, HKV, sh);
    case k16x32: return launch_sel<16, 32>(st, a, T, HKV, sh);
    case k4x16: return launch_sel<4, 16>(st, a, T, HKV, sh);
    case k8x16: return launch_sel<8, 16>(st, a, T, HKV, sh);
    default: return launch_sel<4, 32>(st, a, T, HKV, sh);
    }
}

}  // namespace q36faqb
"""

LAUNCHER = """
// Копия launch_one из q36_fa.cuh под своё ядро: динамический shared у того же SmemT<C>, но атрибут
// MaxDynamicSharedMemorySize навешивается на функцию, поэтому просить его надо отдельно.
template <int Qs, int Slice, int TD>
inline bool launch_one(cudaStream_t st, const ArgsQ& a, int T, int HKV, const Shape& sh) {
    using C = Cfg<Qs, Slice>;
    static bool raised = false;
    if ((int) sh.block.x != C::Threads || (int) sh.grid.x != (T + C::Qs - 1) / C::Qs || (int) sh.grid.y != HKV)
        return false;
    if (sh.shared != sizeof(SmemT<C>)) return false;
    if (!raised) {
        cudaFuncSetAttribute((const void*) &k_fa_qb<Qs, Slice, TD>, cudaFuncAttributePreferredSharedMemoryCarveout, 100);
        if (cudaFuncSetAttribute((const void*) &k_fa_qb<Qs, Slice, TD>, cudaFuncAttributeMaxDynamicSharedMemorySize,
                                 (int) sizeof(SmemT<C>)) != cudaSuccess)
            return false;
        raised = true;
    }
    (void) cudaGetLastError();
    k_fa_qb<Qs, Slice, TD><<<sh.grid, sh.block, sh.shared, st>>>(a);
    return cudaGetLastError() == cudaSuccess;
}

"""


EOL = "\r\n"   # оба источника в дереве - CRLF; новый файл должен совпасть с соседями (.gitattributes их не конвертит)


def byte_perm(a, b, sel):
    """Точная модель __byte_perm(a, b, sel): 8 байт-источник, по байту на разряд селектора."""
    src = [(a >> (8 * i)) & 0xFF for i in range(4)] + [(b >> (8 * i)) & 0xFF for i in range(4)]
    out = 0
    for i in range(4):
        out |= src[(sel >> (4 * i)) & 7] << (8 * i)
    return out & 0xFFFFFFFF


def h2(vals):
    """Два fp16 значения -> uint32 в порядке little-endian (как half2 в регистре)."""
    import struct
    return struct.unpack("<I", struct.pack("<ee", vals[0], vals[1]))[0]


def halves(word):
    import struct
    return struct.unpack("<ee", struct.pack("<I", word))


def qb_math(td, row, blk, inb):
    """Порт qb_unpack: возвращает 8 fp16 значений (код x масштаб блока) в порядке dim c8..c8+7."""
    import struct
    sc = struct.unpack("<e", row[blk * 2:blk * 2 + 2])[0]
    if td == 0:
        base = 16 + blk * 32 + inb
        w = struct.unpack("<II", row[base:base + 8])
        words = [w[0] ^ 0x80808080, w[0] ^ 0x80808080, w[1] ^ 0x80808080, w[1] ^ 0x80808080]
        sels = [0x4140, 0x4342, 0x4140, 0x4342]
        out = []
        for wd, sel in zip(words, sels):
            for v in halves(byte_perm(wd, 0x64646464, sel)):
                out.append((v - 1152.0) * sc)
        return out, sc
    base = 16 + blk * 16 + (inb >> 1)
    x = struct.unpack("<I", row[base:base + 4])[0]
    lo, hi = x & 0x0F0F0F0F, (x >> 4) & 0x0F0F0F0F
    c01, c23 = byte_perm(lo, hi, 0x5140), byte_perm(lo, hi, 0x7362)
    out = []
    for wd, sel in [(c01, 0x4140), (c01, 0x4342), (c23, 0x4140), (c23, 0x4342)]:
        for v in halves(byte_perm(wd, 0x64646464, sel)):
            out.append((v - 1032.0) * sc)
    return out, sc


def reference(td, row, blk, inb):
    """Опорный dequant: q8_0 = scale * int8, q4_0 = scale * (ниблл - 8), по 32 значения на блок."""
    sc = __import__("struct").unpack("<e", row[blk * 2:blk * 2 + 2])[0]
    vals = []
    if td == 0:
        base = 16 + blk * 32
        for j in range(32):
            b = row[base + j]
            vals.append(b - 256 if b > 127 else b)
    else:
        base = 16 + blk * 16
        for j in range(32):
            x = row[base + (j >> 1)]
            n = (x & 0x0F) if (j & 1) == 0 else (x >> 4)
            vals.append(n - 8)
    return [vals[inb + k] * sc for k in range(8)], sc


def verify_math():
    import random
    import struct
    random.seed(7)
    worst = {"0": 0.0, "1": 0.0}
    for trial in range(300):
        for td in (0, 1):
            step = 32 if td == 0 else 16
            rowb = 16 + 8 * step
            row = bytearray(random.randbytes(rowb))
            for blk in range(8):
                for inb in (0, 8, 16, 24):
                    got, sc = qb_math(td, bytes(row), blk, inb)
                    exp, _ = reference(td, bytes(row), blk, inb)
                    if len(got) != 8:
                        sys.exit("qb_math вернул %d значений" % len(got))
                    d = max(abs(g - e) for g, e in zip(got, exp))
                    tol = 1e-3 * max(1.0, abs(sc) * 128)
                    if d > tol:
                        sys.exit("распаковка не сходится: td=%d blk=%d inb=%d дельта %.6g > %.6g"
                                 % (td, blk, inb, d, tol))
                    worst[str(td)] = max(worst[str(td)], d)
    print("verify-math: 300 строк x 8 блоков x 4 смещения, обе разкладки сходятся;"
          " худшая дельта q8=%.3g q4=%.3g (fp16-округление)" % (worst["0"], worst["1"]))


def rd(path):
    """Читает и нормализует переводы строк для поиска якорей; на записи возвращается к EOL."""
    with io.open(path, "r", encoding="utf-8", newline="") as fh:
        return fh.read().replace("\r\n", "\n").replace("\r", "\n")


def wr(path, text):
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text.replace("\n", EOL))


def cnt(text, needle):
    return text.count(needle)


def build_qb(fa_src):
    """Возвращает (текст q36_fa_qb.cuh, список проблем)."""
    bad = []
    i1 = fa_src.find(K_SIG)
    i2 = fa_src.find(K_END)
    if i1 < 0:
        bad.append("не найден якорь сигнатуры k_fa_prefill")
        return None, bad
    if i2 < 0 or i2 < i1:
        bad.append("не найден конец ядра (якорь // The tiles the pilot instantiates)")
        return None, bad
    body = fa_src[i1:i2]
    if body.rstrip().endswith("}"):
        pass
    else:
        bad.append("хвост извлечённого текста не закрывает функцию - якорь конца сместился")
        return None, bad
    for name, anchor, repl in [("K", K_LOAD_ANCHOR, K_LOAD_NEW), ("V", V_LOAD_ANCHOR, V_LOAD_NEW)]:
        n = cnt(body, anchor)
        if n != 1:
            bad.append("в теле ядра загрузка %s встречается %d раз, а должен 1" % (name, n))
            return None, bad
        body = body.replace(anchor, repl)
    # переименования: своё имя ядра, свой аргумент, свой макрос фаз (в base-файле он определён внутри тела)
    body = body.replace(K_SIG,
                        "template <int Qs, int Slice, int TD, int Threads = Cfg<Qs, Slice>::Threads>\n"
                        "__global__ void __launch_bounds__(Threads) k_fa_qb(const ArgsQ a) {")
    body = body.replace("FA_PHASE", "QB_PHASE")
    # в base-файле SmemT<C>& S и `using C = Cfg<Qs, Slice>;` остаются как есть
    text = PRELUDE + body.rstrip() + "\n" + LAUNCHER + POSTLUDE
    return text, bad


def check_engine(engine_src):
    bad = []
    for tag, anchor, _ in EDITS:
        n = cnt(engine_src, anchor)
        if n != 1:
            bad.append("якорь %s: %d совпадений (нужно 1)" % (tag, n))
    return bad


def apply_engine(engine_src):
    out = engine_src
    for tag, anchor, repl in EDITS:
        if cnt(out, anchor) != 1:
            raise SystemExit("якорь %s потерялся при применении - файл уже изменён или изменился" % tag)
        out = out.replace(anchor, repl)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="тоже самое, что без флага: сверить якоря и показать план")
    ap.add_argument("--emit", metavar="FILE", help="сгенерировать q36_fa_qb.cuh в FILE")
    ap.add_argument("--apply", action="store_true", help="записать в дерево движка (нужен --yes)")
    ap.add_argument("--yes", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--verify-math", action="store_true",
                    help="проверить порт qb_unpack опорным dequant'ом, дерево не трогать")
    a = ap.parse_args()

    if a.verify_math:
        verify_math()
        return

    for p in (FA_CUH, ENGINE_CU):
        if not os.path.exists(p):
            sys.exit("нет файла %s - проверь путь к дереву" % p)
    fa_src, engine_src = rd(FA_CUH), rd(ENGINE_CU)

    qb, bad = build_qb(fa_src)
    if qb is None:
        sys.exit("генерация не удалась: " + "; ".join(bad))
    ebad = check_engine(engine_src)
    already = "fa_qb" in engine_src
    if ebad and not already:
        print("ПРАВКИ ДВИЖКА: якоря не сходятся:")
        for b in ebad:
            print("   " + b)
    elif ebad and already:
        print("ПРАВКИ ДВИЖКА: похоже, fa_qb уже внесён (в дереве есть 'fa_qb') - якоря %d шт. не сходятся, "
              "это ожидаемо" % len(ebad))

    markers = ["k_fa_qb(const ArgsQ a)", "qb_unpack<TD>(qb_row", "QB_PHASE", "q36_fa_qb_launch",
               "template <int Qs, int Slice, int TD>",
               "magic 1152", "magic 1032"]
    forbidden = ["QB_Q8 ==", "const uint32_t p0", "a.K + (size_t) (c0 + r)", "a.V + (size_t) (c0 + r)", "0x5342"]
    miss = [m for m in markers if qb.count(m) < 1]
    leaked = [f for f in forbidden if f in qb]

    if a.selftest:
        ok = qb.count("qb_unpack<TD>(qb_row") == 2 and not miss and not leaked and \
             "a.K + (size_t) (c0 + r) * a.HD" not in qb and "a.V + (size_t) (c0 + r) * a.HD" not in qb
        print("selftest: строк %d, распаковок %d, маркеры %s, запрещённое %s, якоря движка %s" %
              (qb.count("\n") + 1, qb.count("qb_unpack<TD>(qb_row"),
               "все" if not miss else "пропущено: " + ",".join(miss),
               "нет" if not leaked else "ЕСТЬ: " + ",".join(leaked),
               "все" if not ebad else "%d расхождений" % len(ebad)))
        sys.exit(0 if ok else 1)

    if a.emit:
        wr(a.emit, qb)
        print("записано: %s (%d строк)" % (a.emit, qb.count("\n") + 1))

    if a.apply:
        if miss or leaked:
            sys.exit("генерация сомнительна (маркеры: %s; запрещённое: %s) - сначала --selftest" %
                     (",".join(miss) or "нет", ",".join(leaked) or "нет"))
        if not a.yes:
            sys.exit("--apply требует --yes (пишет в дерево движка)")
        wr(QB_CUH, qb)
        if not already:
            wr(ENGINE_CU, apply_engine(engine_src))
            print("внесено правок в q36_engine.cu: %d" % len(EDITS))
        else:
            print("q36_engine.cu не тронут: fa_qb уже присутствует")
        print("файл: %s" % QB_CUH)
        return

    if not a.emit and not a.selftest:
        print("ЧТО БУДЕТ:")
        print("   новый файл   %s (%d строк)" % (QB_CUH, qb.count("\n") + 1))
        print("   правки       %s" % ", ".join(t for t, _, _ in EDITS))
        print("   включение    STRATA_Q36_FA_QB=1 (или --fa-qb 1), по умолчанию 0 = текущее поведение")
        print("   якоря движка: %s" % ("все по одному" if not ebad else "; ".join(ebad)))


if __name__ == "__main__":
    main()
