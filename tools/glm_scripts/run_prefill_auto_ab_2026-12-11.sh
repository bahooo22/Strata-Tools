#!/bin/bash
set -u
S="C:/Projects/Strata-3060Ti/engine/docs/tools"; EXE="G:/tmp/build-sync7db/strata.exe"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-11_session"; OUT="$G/accept-prefill"; mkdir -p "$OUT"
run(){ local tag=$1 win=$2 pf=$3; export CTX_PREFILL=$pf
  python -X utf8 "$S/ctx_bench.py" --model abiray --window "$win" --suite full --exe "$EXE" --out "$OUT" --tag "$tag" 2>&1 | tail -1; sleep 25; }
run pf8192-32k 32k 8192; run pfauto-32k 32k auto; run pfauto-160k 160k auto; run pf8192-160k 160k 8192; run pf8192-200k 200k 8192; run pfauto-200k 200k auto
unset CTX_PREFILL; echo PREFILL_AB_DONE
