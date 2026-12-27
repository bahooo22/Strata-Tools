#!/bin/bash
set -u
S="C:/Projects/Strata-3060Ti/engine/docs/tools"; EXE="G:/tmp/build-sync7db/strata-q36.exe"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-11_session/accept-sc"; mkdir -p "$OUT"
run(){ local tag=$1 win=$2 sc=$3; if [ "$sc" != 0 ]; then export STRATA_Q36_SUPER_CHUNK=$sc; else unset STRATA_Q36_SUPER_CHUNK; fi
  python -X utf8 "$S/ctx_bench.py" --model kat --window "$win" --suite full --exe "$EXE" --out "$OUT" --tag "$tag" 2>&1 | tail -1; sleep 25; }
run sc-off-160k 160k 0; run sc-on-160k 160k 4; run sc-on-200k 200k 4; run sc-off-200k 200k 0
unset STRATA_Q36_SUPER_CHUNK; echo SC_AB_DONE
