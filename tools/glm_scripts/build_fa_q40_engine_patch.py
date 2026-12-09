#!/usr/bin/env python3
"""Раунд 7: engine-патч FA-q4_0 (набросок). Оригинал — engine main 27101229 q36_engine.cu.

Активация Kq/Vq: пропуск k_kv_f16_kv<KV_Q4>, вызов новой перегрузки launch, комментарий про
k16/v16. НЕ КОМПИЛИРУЕТСЯ как есть: fa_q40_active и q36_fa_launch_q40 — гипотетические
(требуют env-флага и новой перегрузки в q36_fa.cuh поверх fa-q40.patch). Места помечены UNVERIFIED.
"""
import difflib
import pathlib
import sys

ORIG = pathlib.Path(r"E:/tmp/fa-q40-engine/src/qwen35/q36_engine.cu")
OUT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-05_session/pr-fixes/fa-q40-engine.patch")

text = ORIG.read_text(encoding="utf-8")

alloc_old = (
    "        k16 = dalloc_t<__half>((size_t) g.n_head_kv * ctx * g.head_dim);\n"
    "        v16 = dalloc_t<__half>((size_t) g.n_head_kv * ctx * g.head_dim);\n"
)
alloc_new = (
    "        // FA-Q4_0 (UNVERIFIED): k16/v16 stay allocated as the cuBLAS fallback. To reclaim\n"
    "        // 2048 B/position (~192 MiB at 96k) make this conditional on !fa_q40_active once the\n"
    "        // q4_0 loader is validated; the fallback path (!fa_ok) still needs them.\n"
    "        k16 = dalloc_t<__half>((size_t) g.n_head_kv * ctx * g.head_dim);\n"
    "        v16 = dalloc_t<__half>((size_t) g.n_head_kv * ctx * g.head_dim);\n"
)

conv_old = (
    "                    case KV_Q4:\n"
    "                        k_kv_f16_kv<KV_Q4><<<grid1(nkv), kThreads, 0, st>>>(kq[li], vq[li], k16, v16, ctx, P, HD, HKV);\n"
    "                        break;\n"
)
conv_new = (
    "                    case KV_Q4:\n"
    "                        // FA-Q4_0 (UNVERIFIED): the q4_0 FA loader dequantizes kq/vq straight\n"
    "                        // into shared, so skip k16/v16 materialization when it is active.\n"
    "                        // fa_q40_active is a NEW env flag (e.g. STRATA_Q36_FA_Q40) to define.\n"
    "                        if (!fa_q40_active)\n"
    "                            k_kv_f16_kv<KV_Q4><<<grid1(nkv), kThreads, 0, st>>>(kq[li], vq[li], k16, v16, ctx, P, HD, HKV);\n"
    "                        break;\n"
)

launch_old = (
    "                const bool fa_ok = fa_want && q36fa::q36_fa_shape(fa_var, T, HKV, &fa_shape) &&\n"
    "                                   q36fa::q36_fa_launch(fa_shape.grid, fa_shape.block, st, q16, k16, v16, att, T, P,\n"
    "                                                        (int) p0, H, HKV, HD, ctx, 1.0f / sqrtf((float) HD), fa_var);\n"
)
launch_new = (
    "                // FA-Q4_0 (UNVERIFIED): q36_fa_launch_q40 is a NEW overload to add in q36_fa.cuh\n"
    "                // (takes kq/vq + ctx, fills Args.Kq/Vq/ctx/stride_kv_h_bytes). It does not exist\n"
    "                // yet; requires fa-q40.patch (Args + loaders) plus this overload. Not compiled.\n"
    "                const bool fa_ok = fa_want && q36fa::q36_fa_shape(fa_var, T, HKV, &fa_shape) &&\n"
    "                                   (fa_q40_active && kv_type == KV_Q4\n"
    "                                        ? q36fa::q36_fa_launch_q40(fa_shape.grid, fa_shape.block, st, q16, kq[li], vq[li], att, T, P,\n"
    "                                                                   (int) p0, H, HKV, HD, ctx, 1.0f / sqrtf((float) HD), fa_var)\n"
    "                                        : q36fa::q36_fa_launch(fa_shape.grid, fa_shape.block, st, q16, k16, v16, att, T, P,\n"
    "                                                               (int) p0, H, HKV, HD, ctx, 1.0f / sqrtf((float) HD), fa_var));\n"
)

for old, new, name in ((alloc_old, alloc_new, "alloc"), (conv_old, conv_new, "conversion"),
                       (launch_old, launch_new, "launch")):
    if text.count(old) != 1:
        print(f"ERROR: block '{name}' found {text.count(old)} times", file=sys.stderr)
        sys.exit(1)
    text = text.replace(old, new)

orig_lines = ORIG.read_text(encoding="utf-8").splitlines(keepends=True)
diff = difflib.unified_diff(orig_lines, text.splitlines(keepends=True),
                            fromfile="a/src/qwen35/q36_engine.cu", tofile="b/src/qwen35/q36_engine.cu")
OUT.write_text("".join(diff), encoding="utf-8", newline="\n")
print(f"written: {OUT}")