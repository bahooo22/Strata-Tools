#!/usr/bin/env bash
# Проверка компромисса: 96k при ncmoe 33 (36 дал 700.58, 30 обвалился до 60.65).
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session"
OUT="$G/stageJ-ncmoe33-96k.txt"
MODEL="D:\\Strata\\models\\llmfan46\\Qwen3.6-35B-A3B-uncensored-heretic-Q4_K_M.gguf"

{
  echo "== ctx=98304 fill=260000 ncmoe=33 tag=J-ncmoe33-96k =="
  "$PY" -X utf8 "$S/live_llama_128k.py" --model "$MODEL" --tag J-ncmoe33-96k \
    --ctx 98304 --ncmoe 33 --ub 2048 --batch 2048 --fill 260000 --cpt 1.0 --n 128 \
    --port 8081 --timeout 7200 --server-arg=-lv --server-arg=4
  echo "rc=$?"
} > "$OUT" 2>&1
grep -E "^== |\"pp\"|rc=" "$OUT" | cut -c1-300
