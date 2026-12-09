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

for m in abiray heretic; do
  python -X utf8 "$S/general_bench.py" --model "$m" --suite ifeval --out "$OUT/general" 2>&1 | tail -1
done
for m in kat huihui; do
  python -X utf8 "$S/general_bench.py" --model "$m" --suite ifeval --exe "$Q36" --out "$OUT/general" 2>&1 | tail -1
done

python -X utf8 "$S/ctx_bench.py" --model kat --window 200k --suite needle --exe "$Q36" --out "$OUT/grid-fill" --tag kat-200k-needle 2>&1 | tail -1
python -X utf8 "$S/ctx_bench.py" --model huihui --window 200k --suite needle --exe "$Q36" --out "$OUT/grid-fill" --tag huihui-200k-needle 2>&1 | tail -1

echo GRID_REST7_DONE
