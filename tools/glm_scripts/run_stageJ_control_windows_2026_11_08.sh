#!/usr/bin/env bash
# Контроль ncmoe 30 на 44k после серии и окна 128k/160k с ncmoe 36.
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session"
OUT="$G/stageJ-control-and-windows.txt"
MODEL="D:\\Strata\\models\\llmfan46\\Qwen3.6-35B-A3B-uncensored-heretic-Q4_K_M.gguf"

run() {  # $1=ctx $2=fill $3=ncmoe $4=tag
  echo "== ctx=$1 fill=$2 ncmoe=$3 tag=$4 =="
  "$PY" -X utf8 "$S/live_llama_128k.py" --model "$MODEL" --tag "$4" \
    --ctx "$1" --ncmoe "$3" --ub 2048 --batch 2048 --fill "$2" --cpt 1.0 --n 128 \
    --port 8081 --timeout 7200 --server-arg=-lv --server-arg=4
  echo "rc=$?"
}

{
  run 98304 120000 30 J-control30-44k
  run 131072 380000 36 J-ncmoe36-128k
  run 163840 440000 36 J-ncmoe36-160k
} > "$OUT" 2>&1
grep -E "^== |\"pp\"|rc=" "$OUT" | cut -c1-300
