#!/bin/bash
set -u
S="C:/Projects/Strata-3060Ti/engine/docs/tools"; EXE="G:/tmp/build-sync7db/strata.exe"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-11_session"; OUT="$G/accept-q6k"; mkdir -p "$OUT"
run(){ local tag=$1 win=$2 on=$3; if [ "$on" = 1 ]; then export STRATA_PF_FUSED_Q6K=1; else unset STRATA_PF_FUSED_Q6K; fi
  python -X utf8 "$S/ctx_bench.py" --model abiray --window "$win" --suite full --exe "$EXE" --out "$OUT" --tag "$tag" 2>&1 | tail -1; sleep 25; }
run q6k-off-32k 32k 0; run q6k-on-32k 32k 1; run q6k-on-160k 160k 1; run q6k-off-160k 160k 0; run q6k-off-200k 200k 0; run q6k-on-200k 200k 1
unset STRATA_PF_FUSED_Q6K; echo Q6K_AB_DONE
