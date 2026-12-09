#!/usr/bin/env bash
# Зонд №7: активна ли FA-плитка в сборке, что у нас с NVML/cudaMemGetInfo и квантованием KV.
set -u
OURS="/c/Projects/Strata-3060Ti/engine"
OUT="/e/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-23_session/probe7-2026-11-23.txt"
: > "$OUT"
cd "$OURS" || { echo "cd fail" >> "$OUT"; exit 1; }

echo "== q36_fa.cuh: included? launched? which variant is the default now ==" >> "$OUT"
grep -rn "q36_fa.cuh" engine/src/qwen35 2>/dev/null >> "$OUT"
grep -rn -e "q36_fa_launch" -e "STRATA_Q36_FA" engine/src/qwen35 2>/dev/null | head -25 >> "$OUT"

echo >> "$OUT"
echo "== VRAM accounting in our tree: NVML or cudaMemGetInfo ==" >> "$OUT"
grep -rn -e "nvml" -e "cudaMemGetInfo" engine/src engine/include 2>/dev/null | head -20 >> "$OUT"

echo >> "$OUT"
echo "== KV quantization paths in our tree (kv_q8 / fp8 KV / 4-bit) ==" >> "$OUT"
grep -rn -e "kv_q8" -e "KV_Q8" -e "k4v4" -e "kv_fp8" engine/src engine/include 2>/dev/null | head -20 >> "$OUT"
grep -rn -e "STRATA_KV" engine/src/qwen35 2>/dev/null | head -10 >> "$OUT"

echo >> "$OUT"
echo "== our q36 KV dtype on the FA path (k16/v16 f16 or fp32?) ==" >> "$OUT"
grep -n -e "k16" -e "v16" -e "stride_kv_h" engine/src/qwen35/q36_engine.cu 2>/dev/null | head -15 >> "$OUT"

echo >> "$OUT"
wc -c -l "$OUT" >> "$OUT" 2>/dev/null
echo "done"
