#!/bin/bash
set -u
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-07_session/bench_new"
mkdir -p "$OUT"
run() { # mode model
  python -X utf8 "$S/runner_new_bench_2026-12-06.py" --mode "$1" --model "$2" --limit 100 --port 8184 --out "$OUT" 2>&1 | tee -a "$OUT/chain.log"
}
run qwen4 abiray
run qwen4 heretic
run q36 kat
run q36 huihui
echo ALL_DONE
