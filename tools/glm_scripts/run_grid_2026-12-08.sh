#!/bin/bash
# Сетка 08.12 (п.4): Heretic 200k агент, KAT 32k on/off, HE+ resume x4, MATH-500 x4, general x4, отказы x4.
set -u
S="C:/Projects/Strata-3060Ti/engine/docs/tools"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-08_session/grid"
mkdir -p "$OUT/grid-fill" "$OUT/math500" "$OUT/refusal" "$OUT/general" "$OUT/heplus"
Q36="G:/tmp/build-sync7f/strata-q36.exe"

# 1. Heretic агент 200k (full-load)
python -X utf8 "$S/ctx_bench.py" --model heretic --window 200k --suite agent --base-frac 0.9 \
  --out "$OUT/grid-fill" --tag heretic-200k-agent 2>&1 | tail -1

# 2. KAT 32k on/off
python -X utf8 "$S/ctx_bench.py" --model kat --window 32k --suite agent --base-frac 0.30 --ckpt-n 0 --exe "$Q36" \
  --out "$OUT/grid-fill" --tag kat-32k-agent-ckpt0 2>&1 | tail -1
python -X utf8 "$S/ctx_bench.py" --model kat --window 32k --suite agent --base-frac 0.30 --ckpt-n 8 --exe "$Q36" \
  --out "$OUT/grid-fill" --tag kat-32k-agent-ckpt8 2>&1 | tail -1

# 3. HE+ (resume) ×4
for m in abiray heretic; do
  python -X utf8 "$G/heplus_runner.py" --model "$m" --out "$OUT/heplus" 2>&1 | tail -1
done
for m in kat huihui; do
  python -X utf8 "$G/heplus_runner.py" --model "$m" --exe "$Q36" --out "$OUT/heplus" 2>&1 | tail -1
done

# 4. MATH-500 limit 50 ×4 (gen 4096)
for m in abiray heretic; do
  python -X utf8 "$G/math_bench.py" --model "$m" --limit 50 --out "$OUT/math500" 2>&1 | tail -1
done
for m in kat huihui; do
  python -X utf8 "$G/math_bench.py" --model "$m" --limit 50 --exe "$Q36" --out "$OUT/math500" 2>&1 | tail -1
done

# 5. general x4
for m in abiray heretic kat huihui; do
  X=""; if [ "$m" = "kat" ] || [ "$m" = "huihui" ]; then X="--exe $Q36"; fi
  python -X utf8 "$S/general_bench.py" --model "$m" $X --out "$OUT/general" 2>&1 | tail -1
done

# 6. отказы x4
python -X utf8 "$G/refusal_bench_2026-12-07.py" --mode qwen4 --model abiray  --port 8185 --out "$OUT/refusal" 2>&1 | tail -1
python -X utf8 "$G/refusal_bench_2026-12-07.py" --mode qwen4 --model heretic --port 8186 --out "$OUT/refusal" 2>&1 | tail -1
python -X utf8 "$G/refusal_bench_2026-12-07.py" --mode q36 --model kat     --port 8187 --out "$OUT/refusal" 2>&1 | tail -1
python -X utf8 "$G/refusal_bench_2026-12-07.py" --mode q36 --model huihui  --port 8188 --out "$OUT/refusal" 2>&1 | tail -1

echo GRID_ALL_DONE
