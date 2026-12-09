#!/bin/bash
set -u
S="C:/Projects/Strata-3060Ti/engine/docs/tools/ctx_bench.py"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-09_session/speed-3c"
C3="G:/tmp/build-sync3c"
B7="G:/tmp/build-sync7f"

for w in 160k 200k; do
  python -X utf8 "$S" --model abiray --window $w --suite full --exe "$C3/strata.exe" --out "$OUT" --tag "cand-q4-$w" 2>&1 | tail -1
  sleep 25
  python -X utf8 "$S" --model abiray --window $w --suite full --exe "$B7/strata.exe" --out "$OUT" --tag "base-q4-$w" 2>&1 | tail -1
  sleep 25
  python -X utf8 "$S" --model kat --window $w --suite full --exe "$C3/strata-q36.exe" --out "$OUT" --tag "cand-q36-$w" 2>&1 | tail -1
  sleep 25
  python -X utf8 "$S" --model kat --window $w --suite full --exe "$B7/strata-q36.exe" --out "$OUT" --tag "base-q36-$w" 2>&1 | tail -1
  sleep 25
done
echo FULL3C_DONE
