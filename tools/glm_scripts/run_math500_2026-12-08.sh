#!/bin/bash
set -u
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-08_session/math500"
mkdir -p "$OUT"
for m in abiray heretic; do
  python -X utf8 "$S/math_bench.py" --model "$m" --limit 50 --out "$OUT" 2>&1 | tail -1
done
for m in kat huihui; do
  python -X utf8 "$S/math_bench.py" --model "$m" --limit 50 --out "$OUT" --exe "G:/tmp/build-r2/strata-q36.exe" 2>&1 | tail -1
done
echo MATH_DONE
