#!/bin/bash
# Q5 200k AB/BA repeat: off, on, on, off (4 прогона)
set -u
S="C:/Projects/Strata-3060Ti/engine/docs/tools"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-10_session/accept-q5-repeat"
EXE="G:/tmp/build-sync7db/strata.exe"
mkdir -p "$OUT"
run(){ local tag=$1 win=$2 af=$3; if [ "$af" = 1 ]; then export STRATA_ADAPT_FETCH=1; else unset STRATA_ADAPT_FETCH; fi
  python -X utf8 "$S/ctx_bench.py" --model abiray --window "$win" --suite full --exe "$EXE" --out "$OUT" --tag "$tag" 2>&1 | tail -1; sleep 25; }
run q5-ab-off-200k 200k 0
run q5-ab-on-200k 200k 1
run q5-ba-on-200k 200k 1
run q5-ba-off-200k 200k 0
unset STRATA_ADAPT_FETCH
echo Q5_REPEAT_DONE
