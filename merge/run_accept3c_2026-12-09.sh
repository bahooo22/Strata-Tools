#!/bin/bash
set -u
S="C:/Projects/Strata-3060Ti/engine/docs/tools/ctx_bench.py"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-09_session"
C3="G:/tmp/build-sync3c"
B7="G:/tmp/build-sync7f"

python -X utf8 "$G/accept_3c.py" --out "$OUT/accept-3c" --smoke 2>&1 | tail -2

for i in 1 2 3; do
  python -X utf8 "$S" --model abiray --window 32k --suite full --exe "$C3/strata.exe" --out "$OUT/speed-3c" --tag "cand-q4-32k-$i" 2>&1 | tail -1
  python -X utf8 "$S" --model abiray --window 32k --suite full --exe "$B7/strata.exe" --out "$OUT/speed-3c" --tag "base-q4-32k-$i" 2>&1 | tail -1
done
for i in 1 2 3; do
  python -X utf8 "$S" --model kat --window 32k --suite full --exe "$C3/strata-q36.exe" --out "$OUT/speed-3c" --tag "cand-q36-32k-$i" 2>&1 | tail -1
  python -X utf8 "$S" --model kat --window 32k --suite full --exe "$B7/strata-q36.exe" --out "$OUT/speed-3c" --tag "base-q36-32k-$i" 2>&1 | tail -1
done

for w in 160k 200k; do
  python -X utf8 "$S" --model abiray --window $w --suite full --exe "$C3/strata.exe" --out "$OUT/speed-3c" --tag "cand-q4-$w" 2>&1 | tail -1
  python -X utf8 "$S" --model abiray --window $w --suite full --exe "$B7/strata.exe" --out "$OUT/speed-3c" --tag "base-q4-$w" 2>&1 | tail -1
  python -X utf8 "$S" --model kat --window $w --suite full --exe "$C3/strata-q36.exe" --out "$OUT/speed-3c" --tag "cand-q36-$w" 2>&1 | tail -1
  python -X utf8 "$S" --model kat --window $w --suite full --exe "$B7/strata-q36.exe" --out "$OUT/speed-3c" --tag "base-q36-$w" 2>&1 | tail -1
done
echo SPEED3C_DONE
