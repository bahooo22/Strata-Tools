#!/usr/bin/env bash
# Read-only probe #3: reachability of upstream 0.2.19 changes into the q36 path,
# the sm_86 default rules, and the exact env names the range introduces.
set -u

REPO="${REPO:-C:/Projects/Strata-3060Ti/engine}"
BASE=6e38f588a
TIP=c6f6427d9
SESS="${SESS:-E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-23_session}"
g() { git -C "$REPO" "$@"; }
mkdir -p "$SESS"

# ---- F. q36 reachability: what the q36 path actually calls -----------------
F="$SESS/q36-reach-2026-11-23.txt"
{
  echo "== q36 files on disk at HEAD =="
  ls -1 "$REPO/engine/src/qwen35"
  echo
  echo "== symbols from the changed upstream files, referenced in q36 sources (working tree) =="
  for s in dense_i8_tc vhead_bitplane native_mmvq native_expert_grouped moe_fused_iq gr_up_q8 dflash2 shared_expert moe_p1a resident_hits_plan arm_cpu_share gemm_mxfp8 megakernel fused_gr iq4_xs; do
    echo "-- $s"
    grep -rn "$s" "$REPO/engine/src/qwen35" 2>/dev/null | head -8
  done
  echo
  echo "== which upstream files the q36 include-chain pulls =="
  grep -rn '#include' "$REPO/engine/src/qwen35/q36_engine.cu" | head -40
  echo
  echo "== q36_engine.cu at TIP: does it call the new INT8 TC or bitplane head? =="
  g grep -n -E 'dense_i8_tc|vhead_bitplane|native_head' "$TIP" -- engine/src/qwen35 | head -12
  echo "(empty means no)"
} > "$F" 2>&1

# ---- G. sm_86 default rules in full context --------------------------------
G="$SESS/sm86-rules-2026-11-23.txt"
{
  echo "== fused_tile::s86_class and the SM-count gates =="
  g grep -n -A22 's86_class' "$TIP" -- engine/include engine/src/prefill | head -70
  echo
  echo "== dev_info(): the sm_86 / sm_120 default switches (moe_fused_iq.cu:2630-2700) =="
  g show "$TIP:engine/src/prefill/moe_fused_iq.cu" 2>/dev/null | sed -n '2630,2700p'
  echo
  echo "== native_mmvq dev_class + kIlRowsShared table =="
  g show "$TIP:engine/src/kernels/cuda/native_mmvq.cu" 2>/dev/null | sed -n '1340,1380p'
  g show "$TIP:engine/src/kernels/cuda/native_mmvq.cu" 2>/dev/null | sed -n '3670,3730p'
  echo
  echo "== dense_i8_tc min-T gate and its supported types =="
  g show "$TIP:engine/src/kernels/cuda/native_mmvq.cu" 2>/dev/null | sed -n '3575,3612p'
  g grep -n -A12 'bool dense_i8_tc_decode_enabled\|bool dense_i8_tc_prefill_enabled\|dense_i8_tc_type_ok' "$TIP" -- engine/src/kernels/cuda/dense_i8_tc.cu | head -60
  echo
  echo "== the sm_86 default env table (STRATA_SM86_PERF) =="
  g grep -n -B6 -A40 'STRATA_SM86_PERF' "$TIP" -- engine/src engine/include | head -90
} > "$G" 2>&1

# ---- H. the two-line diff in our own q36 fused file ------------------------
H="$SESS/q36-fused-diff-2026-11-23.txt"
{
  echo "== engine/src/prefill/moe_fused_iq_q36.cu full diff BASE..TIP =="
  g diff "$BASE..$TIP" -- engine/src/prefill/moe_fused_iq_q36.cu
  echo
  echo "== iq_kernels.cu: the use_sub8 down reduction and its env switch =="
  g grep -n -B4 -A20 'use_sub8' "$TIP" -- engine/src/kernels/cuda/iq_kernels.cu | head -60
  echo "-- any STRATA_DOWN_SUB8 in upstream?"
  g grep -n 'STRATA_DOWN_SUB8' "$TIP" | head -5
  echo "(empty means the env name does not exist upstream)"
  echo
  echo "== fused_gr.cu: the sm_80 tensor-core gate for GR q8 =="
  g grep -n -B8 -A18 'STRATA_GR_Q8_TC_SM80' "$TIP" -- engine/src/kernels/cuda/fused_gr.cu | head -70
  echo
  echo "== dflash2.cu: SM80 TC gate + env =="
  g grep -n -B6 -A14 'STRATA_DF2_TC_SM80' "$TIP" -- engine/src/kernels/cuda/dflash2.cu | head -50
  echo
  echo "== verify_kernels.cu: WDDM TDR escape constants =="
  g grep -n -B3 -A12 'kWddmTdrEscapeNs\|kWddmCapNs' "$TIP" -- engine/src/kernels/cuda/verify_kernels.cu | head -40
  echo
  echo "== vhead_bitplane: arch gate =="
  g grep -n -B3 -A12 'vhead_bitplane_supported' "$TIP" -- engine/src/kernels/cuda/vhead_bitplane.cu | head -40
} > "$H" 2>&1

# ---- I. the complete list of env keys added in the range --------------------
I="$SESS/env-added-2026-11-23.txt"
{
  echo "== every STRATA_*/INK_* env name appearing on added lines, with the file that adds it =="
  g diff "$BASE..$TIP" -U0 | awk '
    /^\+\+\+ b\// {file=substr($0,7)}
    /^\+/ && /getenv\(/ {
      line=$0
      while (match(line, /getenv\("[A-Z0-9_]+"/)) {
        name=substr(line, RSTART+8, RLENGTH-9)
        print name "\t" file
        line=substr(line, RSTART+RLENGTH)
      }
    }' | sort -u
} > "$I" 2>&1

for f in "$F" "$G" "$H" "$I"; do
  printf '%s lines=%s bytes=%s\n' "$f" "$(wc -l < "$f")" "$(wc -c < "$f")"
done
