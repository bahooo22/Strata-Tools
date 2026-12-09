#!/usr/bin/env bash
# Пересъём окон 64k и 80k при ncmoe 36 (утром при 28 было 92.0 и 58.1 pp).
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session"
OUT="$G/stageJ-ncmoe36-short.txt"
MODEL="D:\\Strata\\models\\llmfan46\\Qwen3.6-35B-A3B-uncensored-heretic-Q4_K_M.gguf"

run() {  # $1=ctx $2=fill $3=tag
  echo "== ctx=$1 fill=$2 tag=$3 =="
  "$PY" -X utf8 "$S/live_llama_128k.py" --model "$MODEL" --tag "$3" \
    --ctx "$1" --ncmoe 36 --ub 2048 --batch 2048 --fill "$2" --cpt 1.0 --n 128 \
    --port 8081 --timeout 7200 --server-arg=-lv --server-arg=4
  echo "rc=$?"
}

{
  run 65536 190000 J-ncmoe36-64k
  run 81920 230000 J-ncmoe36-80k
} > "$OUT" 2>&1
grep -E "^== |\"pp\"|rc=" "$OUT" | cut -c1-300
