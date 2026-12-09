#!/bin/bash
set -u
S="C:/Projects/Strata-3060Ti/engine/docs/tools"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-08_session/grid"
Q36="G:/tmp/build-sync7f/strata-q36.exe"

for m in abiray heretic; do
  python -X utf8 "$S/general_bench.py" --model "$m" --limit 30 --out "$OUT/general" 2>&1 | tail -1
done
for m in kat huihui; do
  python -X utf8 "$S/general_bench.py" --model "$m" --limit 30 --exe "$Q36" --out "$OUT/general" 2>&1 | tail -1
done

echo GRID_REST8_DONE
