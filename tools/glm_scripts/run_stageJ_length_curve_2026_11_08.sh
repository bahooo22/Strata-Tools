#!/usr/bin/env bash
# Кривая pp от длины промпта при неизменных флагах (ncmoe 30, -b 2048, -lv 4).
# Точки: 120 000 и 180 000 символов master.txt (≈44k и ≈66k токенов); 22k и 86k уже сняты.
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session"
OUT="$G/stageJ-length-curve.txt"
MODEL="D:\\Strata\\models\\llmfan46\\Qwen3.6-35B-A3B-uncensored-heretic-Q4_K_M.gguf"

run() {  # $1=fill $2=tag
  echo "== fill=$1 tag=$2 =="
  "$PY" -X utf8 "$S/live_llama_128k.py" --model "$MODEL" --tag "$2" \
    --ctx 98304 --ncmoe 30 --ub 2048 --batch 2048 --fill "$1" --cpt 1.0 --n 128 \
    --port 8081 --timeout 5400 --server-arg=-lv --server-arg=4
  echo "rc=$?"
}

{
  run 120000 J-len-44k
  run 180000 J-len-66k
} > "$OUT" 2>&1
echo "written: $OUT"
grep -E "^== |\"pp\"|rc=" "$OUT" | cut -c1-300
