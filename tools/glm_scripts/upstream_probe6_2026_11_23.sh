#!/usr/bin/env bash
# Зонд №6: кто читает sm_86-дефолты 0.2.19 и достижим ли этот путь из q36; что говорят наши профили/конфиг.
set -u
OURS="/c/Projects/Strata-3060Ti/engine"
TIP=c6f6427d9
OUT="/e/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-23_session/probe6-2026-11-23.txt"
: > "$OUT"
cd "$OURS" || { echo "cd fail" >> "$OUT"; exit 1; }

keys=(STRATA_DEQUANT_SIDE STRATA_QFUSE STRATA_LFUSE STRATA_PLE_COMPACT STRATA_PLE_COPY_STREAM
      STRATA_PF_FUSED_KQ STRATA_ATTN_DAILY STRATA_GR_UP75 STRATA_GU_SWIGLU STRATA_QSA_ROWS
      STRATA_B6_MMVQ_ROWS STRATA_CPU_IQ_ALL_EXACT1 STRATA_ADAPT_LAG)

echo "== reader files at TIP (engine/ only, no inkling2/sycl/metal) ==" >> "$OUT"
for k in "${keys[@]}"; do
  f=$(git grep -l -F "$k" "$TIP" -- 'engine/src' 'engine/include' 2>/dev/null | sed "s|$TIP:engine/||" | tr '\n' ' ')
  printf '%-26s <= %s\n' "$k" "${f:-none}" >> "$OUT"
done

echo >> "$OUT"
echo "== do our q36 sources reach those readers? (call-site names in src/qwen35) ==" >> "$OUT"
for k in "${keys[@]}"; do
  n=$(grep -rlF "$k" engine/src/qwen35 2>/dev/null | tr '\n' ' ')
  printf '%-26s q36-mention: %s\n' "$k" "${n:-none}" >> "$OUT"
done

echo >> "$OUT"
echo "== our harness / scripts / configs: any of these keys pinned by hand ==" >> "$OUT"
for k in "${keys[@]}"; do
  n=$(grep -rlF "$k" harness scripts packaging docs 2>/dev/null | grep -v '^engine/' | tr '\n' ' ')
  printf '%-26s ours-config: %s\n' "$k" "${n:-none}" >> "$OUT"
done

echo >> "$OUT"
echo "== does our engine print the sm_86 default line? (apply_nv_defaults call sites) ==" >> "$OUT"
git grep -n -e "apply_nv_defaults" "$TIP" -- engine/src | head -8 >> "$OUT"
grep -rn "apply_nv_defaults" engine/src --include='*.cpp' --include='*.cu' 2>/dev/null | head -8 >> "$OUT"

echo >> "$OUT"
echo "== q36: hyper-connection (HC) and PLE present in our family path? ==" >> "$OUT"
grep -rn -e "hyper_conn" -e "hc_read" -e "STRATA_HC" -e "ple_" engine/src/qwen35/q36_engine.cu 2>/dev/null | head -15 >> "$OUT"

echo >> "$OUT"
wc -c -l "$OUT" >> "$OUT" 2>/dev/null
echo "done"
