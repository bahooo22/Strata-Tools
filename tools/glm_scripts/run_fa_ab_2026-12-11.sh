#!/bin/bash
set -u
S="C:/Projects/Strata-3060Ti/engine/docs/tools"; EXE="G:/tmp/build-sync7db/strata-q36.exe"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-11_session"
OUT="$G/accept-fa"; mkdir -p "$OUT"
for i in $(seq 1 120); do grep -q SC_AB_DONE "$G/sc-ab.log" 2>/dev/null && break; sleep 20; done
run(){ local tag=$1 win=$2 fa=$3; if [ "$fa" = all ]; then export STRATA_Q36_FA_LAYER=-2; else unset STRATA_Q36_FA_LAYER; fi
  python -X utf8 "$S/ctx_bench.py" --model kat --window "$win" --suite full --exe "$EXE" --out "$OUT" --tag "$tag" 2>&1 | tail -1; sleep 25; }
run fa-off-160k 160k 0; run fa-on-160k 160k all; run fa-on-200k 200k all; run fa-off-200k 200k 0
unset STRATA_Q36_FA_LAYER; echo FA_AB_DONE
