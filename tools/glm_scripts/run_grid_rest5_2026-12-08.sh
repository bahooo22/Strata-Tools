#!/bin/bash
set -u
S="C:/Projects/Strata-3060Ti/engine/docs/tools"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-08_session/grid"
Q36="G:/tmp/build-sync7f/strata-q36.exe"

for m in abiray heretic; do
  python -X utf8 "$S/general_bench.py" --model "$m" --limit 30 --out "$OUT/general" 2>&1 | tail -1
done
for m in kat huihui; do
  python -X utf8 "$S/general_bench.py" --model "$m" --limit 30 --exe "$Q36" --out "$OUT/general" 2>&1 | tail -1
done

python -X utf8 "$G/heplus_runner.py" --model kat --exe "$Q36" --out "$OUT/heplus" 2>&1 | tail -1
python -X utf8 "$G/heplus_runner.py" --model huihui --exe "$Q36" --out "$OUT/heplus" 2>&1 | tail -1

echo GRID_REST5_DONE
