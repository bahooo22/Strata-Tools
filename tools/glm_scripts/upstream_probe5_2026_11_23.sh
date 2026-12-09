#!/usr/bin/env bash
# Зонд №5: таблица sm_86 дефолтов, достижимость bitplane head и INT8 TC из q36, MAX_NCOLS, смысл iq_kernels-кейсов.
set -u
OURS="/c/Projects/Strata-3060Ti/engine"
TIP=c6f6427d9
OUT="/e/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-23_session/probe5-2026-11-23.txt"
: > "$OUT"
cd "$OURS" || { echo "cd fail" >> "$OUT"; exit 1; }

echo "== nv_defaults.cpp: the sm_86 table body at TIP ==" >> "$OUT"
git show "$TIP:engine/src/core/nv_defaults.cpp" 2>/dev/null | grep -n -A60 "8 && mn == 6\|sm86" | head -120 >> "$OUT"

echo >> "$OUT"
echo "== q36: does the LM head go through core/native_head (bitplane carrier)? ==" >> "$OUT"
grep -rn -e "native_head" -e "NativeHead" engine/src/qwen35/ 2>/dev/null | head -20 >> "$OUT"
echo "-- who else uses NativeHead --" >> "$OUT"
git grep -l -F "native_head.hpp" "$TIP" -- engine 2>/dev/null | head -20 >> "$OUT"

echo >> "$OUT"
echo "== q36 native_mmvq call sites: what is nc (columns) there ==" >> "$OUT"
grep -n -B6 -e "K::native_mmvq(" engine/src/qwen35/q36_engine.cu 2>/dev/null | head -80 >> "$OUT"

echo >> "$OUT"
echo "== MAX_NCOLS at TIP and BASE ==" >> "$OUT"
git grep -n -e "MAX_NCOLS" "$TIP" -- engine/include engine/src/kernels/cuda/native_mmvq.cu 2>/dev/null | head -10 >> "$OUT"
git grep -n -e "MAX_NCOLS" 6e38f588a -- engine/include engine/src/kernels/cuda/native_mmvq.cu 2>/dev/null | head -10 >> "$OUT"

echo >> "$OUT"
echo "== iq_kernels.cu at TIP: the case 12/13/17/40 dispatch and DotG 17/40 ==" >> "$OUT"
git show "$TIP:engine/src/kernels/cuda/iq_kernels.cu" 2>/dev/null | grep -n -e "case 17" -e "case 40" -e "case 12" -e "case 13" -e "DotG<17>" -e "DotG<40>" -e "GridOf<17>" -e "GridOf<40>" | head -30 >> "$OUT"

echo >> "$OUT"
echo "== our tree: same markers present in q36-compiled iq_kernels ==" >> "$OUT"
grep -n -e "use_sub8" -e "kDownSplit" -e "pass16" engine/src/kernels/cuda/iq_kernels.cu 2>/dev/null | head -10 >> "$OUT"

echo >> "$OUT"
echo "== STRATA_PF_FUSED_TQ / SM-count default: fused_tq_default.hpp ==" >> "$OUT"
git show "$TIP:engine/include/strata/prefill/fused_tq_default.hpp" 2>/dev/null | head -40 >> "$OUT"

echo >> "$OUT"
echo "== artifact size ==" >> "$OUT"
wc -c -l "$OUT" >> "$OUT" 2>/dev/null
echo "done"
