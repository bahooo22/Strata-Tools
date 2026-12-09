#!/usr/bin/env bash
# Read-only probe #2: what upstream 0.2.19 adds, whether it reaches the q36 path,
# and where our own patch files sit in the working tree.
set -u

REPO="${REPO:-C:/Projects/Strata-3060Ti/engine}"
BASE=6e38f588a
TIP=c6f6427d9
SESS="${SESS:-E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-23_session}"
g() { git -C "$REPO" "$@"; }

mkdir -p "$SESS"

# ---- A. working tree: our own patches -------------------------------------
A="$SESS/worktree-ours-2026-11-23.txt"
{
  echo "== HEAD =="
  g log -1 --format='%H%n%ad%n%s' --date=iso HEAD
  echo
  echo "== branch / ahead-behind vs origin =="
  g status -sb | head -3
  echo
  echo "== tracked files modified vs HEAD under engine/src =="
  g status --porcelain=v1 -- engine/src engine/include | head -60
  echo
  echo "== untracked files under engine/src =="
  g status --porcelain=v1 --untracked-files=all -- engine/src | grep '^??' | head -40
  echo
  echo "== qwen35 dir listing on disk =="
  ls -1 "$REPO/engine/src/qwen35" 2>/dev/null
  echo
  echo "== q36_fa* on disk =="
  find "$REPO/engine/src" -maxdepth 3 -name 'q36_fa*' -printf '%p %s bytes\n' 2>/dev/null
  echo
  echo "== files changed between TIP and working tree (name only, engine/src) =="
  g diff --name-only "$TIP" -- engine/src | head -60
  echo
  echo "== numstat TIP vs working tree for engine/src =="
  g diff --numstat "$TIP" -- engine/src | head -60
} > "$A" 2>&1

# ---- B. does the build/wiring reach q36? ----------------------------------
B="$SESS/wiring-2026-11-23.txt"
NEW='dense_i8_tc|megakernel_gdn|vhead_bitplane|moe_fp8_mxf_tc|moe_fp4_tc|dense_fp4_tc|nvfp4_decode_sm120|rdna_gr|rdna_mmvq|gemm_mxfp8|fused_gr|dflash2|verify_kernels|iq_kernels|shared_expert|native_mmvq|moe_p1a|moe_fused_iq'
{
  echo "== CMake / build refs to the new files at TIP =="
  for f in dense_i8_tc megakernel_gdn vhead_bitplane moe_fp8_mxf_tc moe_fp4_tc dense_fp4_tc nvfp4_decode_sm120 gemm_mxfp8; do
    echo "-- $f"
    g grep -n -h "$f" "$TIP" -- 'engine/CMakeLists.txt' 'engine/cmake' 'CMakeLists.txt' 'cmake' 2>/dev/null | head -6
  done
  echo
  echo "== who calls the new kernels at TIP (symbol refs outside their own file) =="
  for s in dense_i8_tc megakernel_gdn vhead_bitplane moe_fp8_mxf; do
    echo "-- $s"
    g grep -n "$s" "$TIP" -- 'engine/src' 'engine/include' 2>/dev/null | grep -v "kernels/cuda/$s\|prefill/$s" | head -10
  done
  echo
  echo "== q36 references to the touched upstream files at TIP =="
  g grep -n -E "$NEW" "$TIP" -- 'engine/src/qwen35' 2>/dev/null | head -40
  echo
  echo "== includes exported for them =="
  g ls-tree -r --name-only "$TIP" -- engine/include/strata/kernels engine/include/strata/prefill 2>/dev/null | head -60
} > "$B" 2>&1

# ---- C. env switches: all at TIP, and which are new in the range ----------
C="$SESS/env-switches-2026-11-23.txt"
{
  echo "== getenv strings in our paths at TIP =="
  g grep -h -oE 'getenv\("[A-Z0-9_]+"' "$TIP" -- engine/src/prefill engine/src/kernels engine/src/qwen35 engine/src/quant 2>/dev/null \
    | sed 's/getenv("//' | sort -u
  echo
  echo "== getenv strings in our paths at BASE =="
  g grep -h -oE 'getenv\("[A-Z0-9_]+"' "$BASE" -- engine/src/prefill engine/src/kernels engine/src/qwen35 engine/src/quant 2>/dev/null \
    | sed 's/getenv("//' | sort -u > "$SESS/.env_base.tmp"
  cat "$SESS/.env_base.tmp"
  echo
  echo "== NEW env keys in the range (in TIP list, not in BASE list) =="
  g grep -h -oE 'getenv\("[A-Z0-9_]+")' "$TIP" -- engine/src/prefill engine/src/kernels engine/src/qwen35 engine/src/quant 2>/dev/null | sed 's/.*"//;s/"//' | sort -u > "$SESS/.env_tip.tmp"
  comm -23 "$SESS/.env_tip.tmp" "$SESS/.env_base.tmp"
  echo
  echo "== env keys added anywhere in the range (diff added lines only) =="
  g diff "$BASE..$TIP" | grep -E '^\+' | grep -oE 'getenv\("[A-Z0-9_]+"' | sed 's/.*"//' | sort -u
  echo
  echo "== cmake options added in the range =="
  g diff "$BASE..$TIP" -- 'engine/CMakeLists.txt' 'CMakeLists.txt' 'engine/cmake' 'cmake' | grep -E '^\+.*(option\(|STRATA_|set\(CMAKE)' | head -40
  rm -f "$SESS/.env_base.tmp" "$SESS/.env_tip.tmp"
} > "$C" 2>&1

# ---- D. sm_86 defaults in the range ---------------------------------------
D="$SESS/sm86-defaults-2026-11-23.txt"
{
  echo "== added lines mentioning sm_86/sm86 with file context =="
  g diff "$BASE..$TIP" -- engine/src engine/CMakeLists.txt engine/cmake setup.sh | grep -E '^\+' | grep -E 'sm_86|sm86' | head -60
  echo
  echo "== default tables: where sm_86 picks a knob value at TIP =="
  g grep -n -E 'sm86|sm_86' "$TIP" -- engine/src/prefill engine/src/kernels/cuda engine/src/quant 2>/dev/null | head -60
  echo
  echo "== VERIFY_DEVICE_HITS context =="
  g grep -n -B4 -A6 'STRATA_VERIFY_DEVICE_HITS' "$TIP" -- engine 2>/dev/null | head -60
} > "$D" 2>&1

# ---- E. compact symbol-level summary of the q36-relevant diffs -------------
E="$SESS/q36-relevant-symbols-2026-11-23.txt"
{
  for f in engine/src/prefill/moe_fused_iq_q36.cu engine/src/prefill/moe_fused_iq.cu engine/src/kernels/cuda/iq_kernels.cu \
           engine/src/prefill/prefill.cpp engine/src/prefill/gemm.cu engine/src/prefill/kernels.cu \
           engine/src/prefill/moe_p1a.cu engine/src/kernels/cuda/native_mmvq.cu engine/src/kernels/cuda/shared_expert.cu \
           engine/src/kernels/cuda/verify_kernels.cu engine/src/kernels/cuda/fused_gr.cu engine/src/kernels/cuda/dflash2.cu \
           engine/src/prefill/moe_f16_common.cuh engine/src/kernels/cuda/qsa_select.cu; do
    echo "== $f =="
    g diff "$BASE..$TIP" -- "$f" | grep -E '^(@@|\+.*(void |static |__global__|#define|case |if \(|\benv\b|getenv))' | head -45
    echo
  done
} > "$E" 2>&1

for f in "$A" "$B" "$C" "$D" "$E"; do
  printf '%s lines=%s bytes=%s\n' "$f" "$(wc -l < "$f")" "$(wc -c < "$f")"
done
