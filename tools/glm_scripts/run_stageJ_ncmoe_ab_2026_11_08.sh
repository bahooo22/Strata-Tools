#!/usr/bin/env bash
# Быстрый A/B по VRAM-давлению: одинаковый короткий промпт (60 000 симв.), ncmoe 30 против 34.
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session"
OUT="$G/stageJ-ncmoe-ab.txt"
MODEL="D:\\Strata\\models\\llmfan46\\Qwen3.6-35B-A3B-uncensored-heretic-Q4_K_M.gguf"

run() {  # $1=ncmoe $2=tag
  echo "== ncmoe=$1 tag=$2 =="
  nvidia-smi --query-gpu=memory.used,memory.free --format=csv,noheader
  "$PY" -X utf8 "$S/live_llama_128k.py" --model "$MODEL" --tag "$2" \
    --ctx 98304 --ncmoe "$1" --ub 2048 --batch 2048 --fill 60000 --cpt 1.0 --n 128 \
    --port 8081 --timeout 3600 --server-arg=-lv --server-arg=4
  echo "rc=$?"
}

{
  run 30 J-ab-ncmoe30
  run 34 J-ab-ncmoe34
} > "$OUT" 2>&1
echo "written: $OUT"
grep -E "^== |\"pp\"|rc=" "$OUT" | cut -c1-300
