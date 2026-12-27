#!/bin/bash
set -u
S="C:/Projects/Strata-3060Ti/engine/docs/tools"; EXE="G:/tmp/build-q4auto/strata.exe"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-11_session"; OUT="$G/accept-q4auto"; mkdir -p "$OUT"
run(){ local tag=$1 win=$2 on=$3; if [ "$on" = 1 ]; then export STRATA_Q4_PREFILL_AUTO=1; else unset STRATA_Q4_PREFILL_AUTO; fi
  python -X utf8 "$S/ctx_bench.py" --model abiray --window "$win" --suite full --exe "$EXE" --out "$OUT" --tag "$tag" 2>&1 | tail -1; sleep 25; }
run auto-off-32k 32k 0; run auto-on-32k 32k 1; run auto-on-160k 160k 1; run auto-off-160k 160k 0; run auto-off-200k 200k 0; run auto-on-200k 200k 1
unset STRATA_Q4_PREFILL_AUTO; echo Q4AUTO_AB_DONE
