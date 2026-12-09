#!/usr/bin/env bash
# Мерки Q2-аудита (23.11.2026): префлайт окружения, пары номеров HEAD/рабочее дерево,
# пересъёмка чужих якорей. Только чтение: git show / grep / wc, никаких записей в дерево.
# Режимы: --preflight | --anchors | --v2 | --v1 | --v3
set -uo pipefail

REPO="${REPO:-/c/Projects/Strata-3060Ti/engine}"
GLM="${GLM:-/e/eXample/Documents/Source/Github/_work_with_llm/glm}"
SESS="$GLM/2026-11-23_session"
PATCHES="$SESS/niko1221-diff/patches"

E_CU="engine/src/qwen35/q36_engine.cu"
FA_CUH="engine/src/qwen35/q36_fa.cuh"
TC_CU="engine/src/kernels/cuda/dense_i8_tc.cu"
IQ_CU="engine/src/kernels/cuda/iq_kernels.cu"
MMVQ_CU="engine/src/kernels/cuda/native_mmvq.cu"
KER_CUH="engine/src/qwen35/q36_kernels.cuh"

head_lines() { git -C "$REPO" show "HEAD:$1" 2>/dev/null | wc -l; }
work_lines() { [ -f "$REPO/$1" ] && wc -l < "$REPO/$1" || echo none; }

# Якорь одной строкой: метка, файл, ERE. Номера даются парой HEAD/рабочее дерево.
anchor() {
  local h w
  h=$(git -C "$REPO" show "HEAD:$2" 2>/dev/null | grep -nE "$3" | cut -d: -f1 | paste -sd, -)
  w=$(grep -nE "$3" "$REPO/$2" 2>/dev/null | cut -d: -f1 | paste -sd, -)
  printf '%-24s %-42s HEAD:%-22s work:%s\n' "$1" "$(basename "$2")" "${h:-none}" "${w:-none}"
}

preflight() {
  echo "== префлайт =="
  echo "HEAD   : $(git -C "$REPO" rev-parse --short=9 HEAD)  $(git -C "$REPO" log -1 --format=%cd --date=iso-local)"
  echo "subject: $(git -C "$REPO" log -1 --format=%s)"
  echo "branch : $(git -C "$REPO" rev-parse --abbrev-ref HEAD)"
  echo "dirty  : $(git -C "$REPO" status --porcelain | wc -l) записей"
  git -C "$REPO" status --porcelain | head -40
  echo "-- незакоммиченный numstat по интересующим файлам --"
  git -C "$REPO" diff --numstat -- "$E_CU" "$FA_CUH" "$TC_CU" "$IQ_CU" "$MMVQ_CU"
  echo "-- строки: HEAD против рабочего дерева --"
  local f
  for f in "$E_CU" "$FA_CUH" "$TC_CU" "$IQ_CU" "$MMVQ_CU" "$KER_CUH"; do
    printf '%-46s HEAD:%-7s work:%s\n' "$(basename "$f")" "$(head_lines "$f")" "$(work_lines "$f")"
  done
}

anchors() {
  echo "== якоря A7 (пара HEAD/рабочее) =="
  anchor "kGemmT = 8"          "$E_CU"  'kGemmT[[:space:]]*=[[:space:]]*8'
  anchor "shared_gu predikat"  "$E_CU"  'T < 1 \|\| T > 4'
  anchor "shared_gu opred"     "$E_CU"  'bool shared_gu|shared_gu\('
  anchor "shared_gu vyzov"     "$E_CU"  'shared_gu\('
  anchor "FS = n_ff_shexp"     "$E_CU"  'n_ff_shexp'
  anchor "k_to_f16 vyzov"      "$E_CU"  'k_to_f16<<<'
  anchor "k_swiglu"            "$E_CU"  'k_swiglu<<<|__global__ void k_swiglu'
  anchor "mmq sh_down"         "$E_CU"  'mmq\(L\.sh_down|mmq\(.*sh_down'
  anchor "fused_q36"           "$E_CU"  'fused_q36'
  anchor "window_mtp"          "$E_CU"  'window_mtp'
  anchor "spec_step T = D + 1" "$E_CU"  'spec_step'
  anchor "mtp N <= 7 valid"    "$E_CU"  'mtp[^a-z]*(<=|>)[[:space:]]*7|N <= 7'
  anchor "chunk tmax"          "$E_CU"  'tmax'
  anchor "copy_session"        "$E_CU"  'copy_session'
  anchor "kv_block_bytes"      "$E_CU"  'kv_block_bytes'
  anchor "PROFILE env"         "$E_CU"  'STRATA_Q36_PROFILE'
  anchor "verify_cmp sh_gu"    "$E_CU"  'shared_gu q8'
  echo "== якоря ядра =="
  anchor "k_sh_gu"             "$KER_CUH" 'k_sh_gu'
  anchor "q8_row_dot"          "$KER_CUH" 'q8_row_dot'
  anchor "NC parametr"         "$KER_CUH" 'NC'
  anchor "dense_i8_tc_min_t"   "$MMVQ_CU" 'dense_i8_tc_min_t|STRATA_DENSE_I8_TC_MIN_T'
  anchor "TC predikat mmvq"    "$MMVQ_CU" 'n_out >= 1024'
  anchor "default 3 v komm."   "$MMVQ_CU" 'default 3'
  anchor "ksplit kernel"       "$TC_CU"   'dense_i8_tc_decode_ksplit_kernel'
  anchor "stage_dense_rows16"  "$TC_CU"   'stage_dense_rows16'
  anchor "eval_kchunk_tc_smem" "$TC_CU"   'eval_kchunk_tc_smem'
  anchor "NTILES MAX_T"        "$TC_CU"   'NTILES|MAX_T'
}

v2() {
  echo "== V2: cudaMemGetInfo в q36_engine.cu (её снимок -> теперешние номера) =="
  echo "-- HEAD --"
  git -C "$REPO" show "HEAD:$E_CU" | grep -nE 'cudaMemGetInfo' | cut -d: -f1 | paste -sd' ' -
  echo "-- рабочее дерево --"
  grep -nE 'cudaMemGetInfo' "$REPO/$E_CU" | cut -d: -f1 | paste -sd' ' -
  echo "== V2-соседи: q36_fa.cuh:23, SETTINGS.md, patch-markers.json =="
  anchor "fa cuh k_to_f16 comm." "$FA_CUH" 'k_to_f16|q16'
  anchor "SETTINGS Q36" "docs/SETTINGS.md" 'STRATA_Q36_'
  anchor "markers" "tools/packaging/kit/ci/patch-markers.json" '"markers"'
  anchor "recommend batch" "tools/packaging/kit/recommend.py" '"batch"'
}

v1() {
  echo "== V1: пять утверждений, на которых висят её кандидаты в PR =="
  anchor "nv_defaults QFUSE" "engine/src/core/nv_defaults.cpp" 'STRATA_QFUSE|QFUSE'
  anchor "QFUSE chitatel" "engine/src/core/verify.cpp" 'STRATA_QFUSE|qfuse'
  echo "-- (б) STRATA_SM86_DOWN_WS по всему дереву --"
  git -C "$REPO" grep -n 'STRATA_SM86_DOWN_WS' HEAD | head -5
  echo "hits HEAD: $(git -C "$REPO" grep -c 'STRATA_SM86_DOWN_WS' HEAD 2>/dev/null | wc -l)"
  echo "-- (в) fused_tile_rule.hpp: ветки по sm --"
  git -C "$REPO" show "HEAD:engine/include/strata/prefill/fused_tile_rule.hpp" 2>/dev/null | grep -nE '80|sm_|arch' | head -12
  anchor "GU_FMTS X(10) X(11)" "$IQ_CU" 'X\(1[01]\)'
  anchor "D_FMTS" "$IQ_CU" 'STRATA_D_FMTS|STRATA_MMVQ_FMTS|STRATA_GU_FMTS'
  anchor "vec_dot_q2_K_q8_1" "$IQ_CU" 'vec_dot_q2_K_q8_1'
}

v3() {
  echo "== V3: трогает ли апстрим наш q36_fa.cuh (по 82 патчам локально) =="
  if [ ! -d "$PATCHES" ]; then
    echo "PATCHES_NOT_FOUND $PATCHES"
    return 1
  fi
  echo "patcev: $(ls "$PATCHES" | wc -l)"
  echo "-- патчи, где q36_fa.cuh появляется --"
  grep -l 'q36_fa\.cuh' "$PATCHES"/* 2>/dev/null
  echo "hitov: $(grep -l 'q36_fa\.cuh' "$PATCHES"/* 2>/dev/null | wc -l)"
  echo "-- контроль мерки: патчи, где появляется любой q36-файл --"
  echo "q36 anywhere: $(grep -l 'q36' "$PATCHES"/* 2>/dev/null | wc -l)"
  echo "-- контроль индексации имени файла в diff-заголовках --"
  grep -h '^+++ ' "$PATCHES"/* 2>/dev/null | grep -c 'q36'
}

case "${1:---preflight}" in
  --preflight) preflight ;;
  --anchors)   anchors ;;
  --v2)        v2 ;;
  --v1)        v1 ;;
  --v3)        v3 ;;
  *) echo "rezhim: --preflight | --anchors | --v2 | --v1 | --v3"; exit 2 ;;
esac
