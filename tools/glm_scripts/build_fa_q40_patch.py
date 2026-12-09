#!/usr/bin/env python3
"""Генерирует корректный unified diff FA-q4_0 (только загрузчики K/V + Args + launch fill).

Оригинал — q36_fa.cuh ветки pr-fa-mma (04d13e7a). mma-циклы и softmax не трогаются.
Патч-набросок: деквант q4_0 в fp16 shared; полная интеграция (engine hook, отказ от
k16/v16) и компиляция — отдельно, места помечены в отчёте как непроверенные.
"""
import difflib
import pathlib
import sys

ORIG = pathlib.Path(r"E:/tmp/fa-q40/src/qwen35/q36_fa.cuh")
OUT_PATCH = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-05_session/pr-fixes/fa-q40.patch")
OUT_MOD = pathlib.Path(r"E:/tmp/fa-q40-modified/q36_fa.cuh")

text = ORIG.read_text(encoding="utf-8")

# 1) Args: новые поля для q4_0-источника (fp16-поля остаются как fallback)
args_old = "    float scale;                // 1 / sqrt(HD)\n};\n"
args_new = (
    "    float scale;                // 1 / sqrt(HD)\n"
    "    // FA-q4_0 (optional): quantized KV read straight from kq/vq, dequantized to fp16\n"
    "    // in the loader. Source packed by ctx (not P): head kvh at kvh*ctx*rowb,\n"
    "    // rowb = (HD/32)*18 bytes per position. Kq==nullptr selects the fp16 path above.\n"
    "    const uint8_t* Kq;          // q4_0 K blocks (nullptr = use K/fp16)\n"
    "    const uint8_t* Vq;          // q4_0 V blocks\n"
    "    int ctx;                    // source packing length (positions)\n"
    "    size_t stride_kv_h_bytes;   // ctx * (HD/32) * 18\n"
    "};\n"
)

# 2) загрузчик K
k_old = (
    "            uint4 kv0 = make_uint4(0, 0, 0, 0);\n"
    "            if (r < ncol)\n"
    "                kv0 = __ldg(reinterpret_cast<const uint4*>(\n"
    "                    a.K + (size_t) (c0 + r) * a.HD + c8 + (size_t) kvh * a.stride_kv_h));\n"
    "            *reinterpret_cast<uint4*>(&S.kv[r][c8]) = kv0;\n"
)
k_new = (
    "            if (a.Kq != nullptr) {\n"
    "                // q4_0: 8 dims (c8..c8+7) in one 18-byte block (c8 multiple of 8,\n"
    "                // c8%32 in {0,8,16,24}, +7 <= 31); scale d = block's first half.\n"
    "                const size_t rowb = (size_t) (kHD / 32) * 18;\n"
    "                const uint8_t* blk = a.Kq + (size_t) kvh * a.ctx * rowb\n"
    "                                   + (size_t) (c0 + r) * rowb + (size_t) (c8 >> 5) * 18;\n"
    "                const float d = (r < ncol) ? __half2float(*reinterpret_cast<const __half*>(blk)) : 0.f;\n"
    "#pragma unroll\n"
    "                for (int j = 0; j < 8; ++j) {\n"
    "                    const int dd = c8 + j;\n"
    "                    float v = 0.f;\n"
    "                    if (r < ncol) {\n"
    "                        const uint8_t b = blk[2 + ((dd & 31) >> 1)];\n"
    "                        const int q = (dd & 1) ? (b >> 4) : (b & 0xF);\n"
    "                        v = (float) (q - 8) * d;\n"
    "                    }\n"
    "                    S.kv[r][dd] = __float2half_rn(v);\n"
    "                }\n"
    "            } else {\n"
    "                uint4 kv0 = make_uint4(0, 0, 0, 0);\n"
    "                if (r < ncol)\n"
    "                    kv0 = __ldg(reinterpret_cast<const uint4*>(\n"
    "                        a.K + (size_t) (c0 + r) * a.HD + c8 + (size_t) kvh * a.stride_kv_h));\n"
    "                *reinterpret_cast<uint4*>(&S.kv[r][c8]) = kv0;\n"
    "            }\n"
)

# 3) загрузчик V
v_old = (
    "            uint4 vv = make_uint4(0, 0, 0, 0);\n"
    "            if (r < ncol)\n"
    "                vv = __ldg(reinterpret_cast<const uint4*>(\n"
    "                    a.V + (size_t) (c0 + r) * a.HD + c8 + (size_t) kvh * a.stride_kv_h));\n"
    "            *reinterpret_cast<uint4*>(&S.kv[r][c8]) = vv;\n"
)
v_new = (
    "            if (a.Vq != nullptr) {\n"
    "                const size_t rowb = (size_t) (kHD / 32) * 18;\n"
    "                const uint8_t* blk = a.Vq + (size_t) kvh * a.ctx * rowb\n"
    "                                   + (size_t) (c0 + r) * rowb + (size_t) (c8 >> 5) * 18;\n"
    "                const float d = (r < ncol) ? __half2float(*reinterpret_cast<const __half*>(blk)) : 0.f;\n"
    "#pragma unroll\n"
    "                for (int j = 0; j < 8; ++j) {\n"
    "                    const int dd = c8 + j;\n"
    "                    float v = 0.f;\n"
    "                    if (r < ncol) {\n"
    "                        const uint8_t b = blk[2 + ((dd & 31) >> 1)];\n"
    "                        const int q = (dd & 1) ? (b >> 4) : (b & 0xF);\n"
    "                        v = (float) (q - 8) * d;\n"
    "                    }\n"
    "                    S.kv[r][dd] = __float2half_rn(v);\n"
    "                }\n"
    "            } else {\n"
    "                uint4 vv = make_uint4(0, 0, 0, 0);\n"
    "                if (r < ncol)\n"
    "                    vv = __ldg(reinterpret_cast<const uint4*>(\n"
    "                        a.V + (size_t) (c0 + r) * a.HD + c8 + (size_t) kvh * a.stride_kv_h));\n"
    "                *reinterpret_cast<uint4*>(&S.kv[r][c8]) = vv;\n"
    "            }\n"
)

# 4) launch fill (fp16-перегрузка оставляет Kq=nullptr)
launch_old = "    a.stride_kv_h = P * HD; a.scale = scale;\n"
launch_new = (
    "    a.stride_kv_h = P * HD; a.scale = scale;\n"
    "    a.Kq = nullptr; a.Vq = nullptr; a.ctx = ctx;\n"
    "    a.stride_kv_h_bytes = (size_t) ctx * (HD / 32) * 18;\n"
)

for old, new, name in ((args_old, args_new, "Args"), (k_old, k_new, "loader K"),
                       (v_old, v_new, "loader V"), (launch_old, launch_new, "launch")):
    cnt = text.count(old)
    if cnt != 1:
        print(f"ERROR: block '{name}' found {cnt} times (expected 1)", file=sys.stderr)
        sys.exit(1)
    text = text.replace(old, new)

orig_lines = ORIG.read_text(encoding="utf-8").splitlines(keepends=True)
new_lines = text.splitlines(keepends=True)
diff = difflib.unified_diff(orig_lines, new_lines,
                            fromfile="a/src/qwen35/q36_fa.cuh",
                            tofile="b/src/qwen35/q36_fa.cuh")
OUT_PATCH.write_text("".join(diff), encoding="utf-8", newline="\n")
OUT_MOD.parent.mkdir(parents=True, exist_ok=True)
OUT_MOD.write_text(text, encoding="utf-8")
print(f"patch written: {OUT_PATCH}")
print(f"modified written: {OUT_MOD}")