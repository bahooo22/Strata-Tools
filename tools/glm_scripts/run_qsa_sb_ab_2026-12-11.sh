#!/bin/bash
set -u
S="C:/Projects/Strata-3060Ti/engine/docs/tools"; EXE="G:/tmp/build-sync7db/strata-q36.exe"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-11_session"; OUT="$G/accept-qsa"; mkdir -p "$OUT"
export CTX_SUPER_CHUNK=4
run(){ local tag=$1 win=$2 sb=$3; if [ "$sb" = 512 ]; then export STRATA_HALO_Q4_TWO_PASS_SB=512; else unset STRATA_HALO_Q4_TWO_PASS_SB; fi
  python -X utf8 "$S/ctx_bench.py" --model kat --window "$win" --suite full --exe "$EXE" --out "$OUT" --tag "$tag" 2>&1 | tail -1; sleep 25; }
run sb128-160k 160k 128; run sb512-160k 160k 512; run sb512-200k 200k 512; run sb128-200k 200k 128
unset STRATA_HALO_Q4_TWO_PASS_SB CTX_SUPER_CHUNK; echo QSA_SB_DONE
