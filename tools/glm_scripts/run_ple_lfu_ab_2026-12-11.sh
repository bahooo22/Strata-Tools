#!/bin/bash
set -u
S="C:/Projects/Strata-3060Ti/engine/docs/tools"; EXE="G:/tmp/build-q4auto/strata.exe"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-11_session"; OUT="$G/accept-ple"; mkdir -p "$OUT"
run(){ local tag=$1 win=$2 on=$3; if [ "$on" = 1 ]; then export STRATA_PLE_CACHE_LFU=1; else unset STRATA_PLE_CACHE_LFU; fi
  python -X utf8 "$S/ctx_bench.py" --model abiray --window "$win" --suite full --exe "$EXE" --out "$OUT" --tag "$tag" 2>&1 | tail -1; sleep 25; }
run lfu-off-32k 32k 0; run lfu-on-32k 32k 1; run lfu-on-160k 160k 1; run lfu-off-160k 160k 0; run lfu-off-200k 200k 0; run lfu-on-200k 200k 1
unset STRATA_PLE_CACHE_LFU; echo PLE_LFU_DONE
