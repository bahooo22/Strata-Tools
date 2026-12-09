#!/bin/bash
set -u
S="C:/Projects/Strata-3060Ti/engine/docs/tools"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-08_session/grid"
Q36="G:/tmp/build-sync7f/strata-q36.exe"

python -X utf8 "$G/refusal_bench_2026-12-07.py" --mode qwen4 --model abiray  --port 8185 --out "$OUT/refusal" 2>&1 | tail -1
python -X utf8 "$G/refusal_bench_2026-12-07.py" --mode qwen4 --model heretic --port 8186 --out "$OUT/refusal" 2>&1 | tail -1
python -X utf8 "$G/refusal_bench_2026-12-07.py" --mode q36 --model kat     --port 8187 --out "$OUT/refusal" 2>&1 | tail -1
python -X utf8 "$G/refusal_bench_2026-12-07.py" --mode q36 --model huihui  --port 8188 --out "$OUT/refusal" 2>&1 | tail -1

python -X utf8 "$S/general_bench.py" --model kat --exe "$Q36" --out "$OUT/general" 2>&1 | tail -1
python -X utf8 "$S/general_bench.py" --model huihui --exe "$Q36" --out "$OUT/general" 2>&1 | tail -1

python -X utf8 "$G/heplus_runner.py" --model kat --exe "$Q36" --out "$OUT/heplus" 2>&1 | tail -1
python -X utf8 "$G/heplus_runner.py" --model huihui --exe "$Q36" --out "$OUT/heplus" 2>&1 | tail -1

echo GRID_REST4_DONE
