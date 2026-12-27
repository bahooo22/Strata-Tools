#!/bin/bash
set -u
S="C:/Projects/Strata-3060Ti/engine/docs/tools"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
G2="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-09_session/grid2"
Q36="G:/tmp/build-sync7f/strata-q36.exe"
mkdir -p "$G2"/{refusal,general,grid-fill}

# 1. Отказы ×4 — фикс reasoning-aware
python -X utf8 "$G/refusal_bench_2026-12-07.py" --mode qwen4 --model abiray  --port 8185 --out "$G2/refusal" 2>&1 | tail -1
sleep 20
python -X utf8 "$G/refusal_bench_2026-12-07.py" --mode qwen4 --model heretic --port 8186 --out "$G2/refusal" 2>&1 | tail -1
sleep 20
python -X utf8 "$G/refusal_bench_2026-12-07.py" --mode q36 --model kat     --port 8187 --out "$G2/refusal" 2>&1 | tail -1
sleep 20
python -X utf8 "$G/refusal_bench_2026-12-07.py" --mode q36 --model huihui  --port 8188 --out "$G2/refusal" 2>&1 | tail -1
sleep 20

# 2. General ×4 — фикс MC-парсера
for m in abiray heretic; do
  python -X utf8 "$S/general_bench.py" --model "$m" --limit 30 --out "$G2/general" 2>&1 | tail -1
  sleep 20
done
for m in kat huihui; do
  python -X utf8 "$S/general_bench.py" --model "$m" --limit 30 --exe "$Q36" --out "$G2/general" 2>&1 | tail -1
  sleep 20
done

# 3. Huihui 32k reuse on/off
python -X utf8 "$S/ctx_bench.py" --model huihui --window 32k --suite agent --base-frac 0.22 --ckpt-n 0 --exe "$Q36" \
  --out "$G2/grid-fill" --tag huihui-32k-agent-ckpt0 2>&1 | tail -1
sleep 25
python -X utf8 "$S/ctx_bench.py" --model huihui --window 32k --suite agent --base-frac 0.22 --ckpt-n 8 --exe "$Q36" \
  --out "$G2/grid-fill" --tag huihui-32k-agent-ckpt8 2>&1 | tail -1
sleep 25

# 4. FULL 200k heretic (закрыть «—»)
python -X utf8 "$S/ctx_bench.py" --model heretic --window 200k --suite full --out "$G2/grid-fill" --tag heretic-200k-full 2>&1 | tail -1
sleep 25

echo GRID2_CORE_DONE
