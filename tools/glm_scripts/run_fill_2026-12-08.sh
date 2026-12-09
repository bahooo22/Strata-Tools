#!/bin/bash
# Дополнение сетки 08.12: Heretic агент 200k + KAT 32k агент reuse on/off.
set -u
S="C:/Projects/Strata-3060Ti/engine/docs/tools"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-08_session/grid-fill"
mkdir -p "$OUT"

python -X utf8 "$S/ctx_bench.py" --model heretic --window 200k --suite agent --base-frac 0.9 \
  --out "$OUT" --tag heretic-200k-agent 2>&1 | tail -2

python -X utf8 "$S/ctx_bench.py" --model kat --window 32k --suite agent --ckpt-n 0 \
  --exe "G:/tmp/build-r2/strata-q36.exe" --out "$OUT" --tag kat-32k-agent-ckpt0 2>&1 | tail -2

python -X utf8 "$S/ctx_bench.py" --model kat --window 32k --suite agent --ckpt-n 8 \
  --exe "G:/tmp/build-r2/strata-q36.exe" --out "$OUT" --tag kat-32k-agent-ckpt8 2>&1 | tail -2

echo GRID_FILL_DONE
