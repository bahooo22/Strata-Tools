#!/usr/bin/env bash
# Зонд №4: для каждого маркера 0.2.19 - число вхождений в TIP апстрима, в нашем HEAD и в рабочем дереве,
# плюс коммит диапазона, который его добавил. Только чтение.
set -u
OURS="/c/Projects/Strata-3060Ti/engine"
TIP=c6f6427d9
BASE=6e38f588a
HEAD_SHA=$(git -C "$OURS" rev-parse HEAD)
OUT="/e/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-23_session/markers-2026-11-23.txt"
: > "$OUT"
cd "$OURS" || { echo "cd fail" >> "$OUT"; exit 1; }

markers=(
  kS86Wide kS86Kq kStaged s86_class kq_takes kKqMinAvg
  use_sub8 kDownSplit "DotG<17>" "DotG<40>" pass16
  kIlRows_86 kIlRowsShared dev_class q8_0_rows1 STRATA_Q80_ROWS1
  dense_i8_tc_mmvq dense_i8_tc_supported STRATA_DENSE_I8_TC STRATA_DENSE_I8_TC_MIN_T
  STRATA_PREFILL_DENSE_I8_TC vhead_bitplane_enabled STRATA_VHEAD_BITPLANE
  gr_mma_s8_m16n8k32 gr_mma_bf16_m16n8k16 STRATA_GR_Q8_TC_SM80
  attn_part_tc_kernel STRATA_DF2_TC_SM80 df2_mma_bf16_m16n8k16
  resident_hits_plan route_tail_renorm wait_flag_ge kWddmTdrEscapeNs
  STRATA_PF_P1A_FL3 STRATA_PF_P1A_PLAIN arm_cpu_share cudaHostAlloc
  STRATA_SM86_PERF STRATA_PF_FUSED_SM86 STRATA_PF_FUSED_TQ STRATA_VERIFY_DEVICE_HITS
)

echo "== HEAD $HEAD_SHA ; upstream TIP $TIP, BASE $BASE ==" >> "$OUT"
echo "marker | TIP | ourHEAD | worktree-files | adding commit in BASE..TIP" >> "$OUT"
for m in "${markers[@]}"; do
  a=$(git grep -c -F -e "$m" "$TIP" -- engine 2>/dev/null | wc -l)
  b=$(git grep -c -F -e "$m" "$HEAD_SHA" -- engine 2>/dev/null | wc -l)
  c=$(grep -rlF --include='*.cu' --include='*.cuh' --include='*.cpp' --include='*.hpp' -e "$m" engine 2>/dev/null | wc -l)
  d=$(git log --oneline -1 -S"$m" "$BASE..$TIP" 2>/dev/null | head -1)
  [ -z "$d" ] && d="(not added in range)"
  printf '%-30s | %3s | %3s | %3s | %s\n' "$m" "$a" "$b" "$c" "$d" >> "$OUT"
done

echo >> "$OUT"
echo "== commits in range touching fused_tile_rule.hpp ==" >> "$OUT"
git log --oneline "$BASE..$TIP" -- engine/include/strata/prefill/fused_tile_rule.hpp >> "$OUT" 2>&1

echo >> "$OUT"
echo "== our tree: does q36 call the fused tile rule / native_mmvq multi-column guard? ==" >> "$OUT"
grep -rn -e "pick_ww" -e "fused_tile::pick" -e "MAX_NCOLS" engine/src/prefill/fused_tile_rule.hpp engine/include/strata/prefill/fused_tile_rule.hpp 2>/dev/null | head -20 >> "$OUT"

echo >> "$OUT"
echo "== our q36 lm-head path: what does it use for the head (candidate for bitplane)? ==" >> "$OUT"
grep -rn -e "native_head" -e "head_mmvq" -e "logits" engine/engine/src/qwen35/q36_engine.cu 2>/dev/null | grep -i -e head | head -25 >> "$OUT"
grep -rn -e "native_head" -e "vhead" engine/src/core/native_head.cpp 2>/dev/null | head -20 >> "$OUT"

echo >> "$OUT"
echo "== bytes / lines of artifact ==" >> "$OUT"
wc -c -l "$OUT" >> "$OUT" 2>/dev/null
echo "rc=$?"
