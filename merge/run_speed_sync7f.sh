#!/bin/bash
# FAST 32k x3 full: кандидат sync7f vs эталон, q4lite (abiray) и q36 (kat).
set -u
S="C:/Projects/Strata-3060Ti/engine/docs/tools"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-08_session/speed-sync7f"
mkdir -p "$OUT"
for i in 1 2 3; do
  python -X utf8 "$S/ctx_bench.py" --model abiray --window 32k --suite full --exe "G:/tmp/build-sync7f/strata.exe" \
    --out "$OUT" --tag "cand-q4-32k-$i" 2>&1 | tail -1
  python -X utf8 "$S/ctx_bench.py" --model abiray --window 32k --suite full --exe "G:/tmp/build-q4lite-merge028/strata.exe" \
    --out "$OUT" --tag "base-q4-32k-$i" 2>&1 | tail -1
done
for i in 1 2 3; do
  python -X utf8 "$S/ctx_bench.py" --model kat --window 32k --suite full --exe "G:/tmp/build-sync7f/strata-q36.exe" \
    --out "$OUT" --tag "cand-q36-32k-$i" 2>&1 | tail -1
  python -X utf8 "$S/ctx_bench.py" --model kat --window 32k --suite full --exe "G:/tmp/build-r2/strata-q36.exe" \
    --out "$OUT" --tag "base-q36-32k-$i" 2>&1 | tail -1
done
echo SPEED_DONE
