#!/bin/bash
set -u
S="C:/Projects/Strata-3060Ti/engine/docs/tools"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
G2="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-09_session/grid2"
Q36="G:/tmp/build-sync7f/strata-q36.exe"

for m in abiray heretic; do
  python -X utf8 "$S/general_bench.py" --model "$m" --limit 30 --out "$G2/general" 2>&1 | tail -1
  sleep 20
done
for m in kat huihui; do
  python -X utf8 "$S/general_bench.py" --model "$m" --limit 30 --exe "$Q36" --out "$G2/general" 2>&1 | tail -1
  sleep 20
done

for m in abiray heretic; do
  python -X utf8 "$G/math_bench.py" --model "$m" --limit 50 --out "$G2/math500" 2>&1 | tail -1
  sleep 20
done
for m in kat huihui; do
  python -X utf8 "$G/math_bench.py" --model "$m" --limit 50 --exe "$Q36" --out "$G2/math500" 2>&1 | tail -1
  sleep 20
done

echo GRID2_FULL_DONE
