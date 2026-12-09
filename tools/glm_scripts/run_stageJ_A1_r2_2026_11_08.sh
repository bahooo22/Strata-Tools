#!/usr/bin/env bash
# Этап J, контроль A1: 96k Q4_K_M, промпт 260 000, ncmoe 30, -b 2048, -lv 4, таймаут 7200.
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session"
OUT="$G/stageJ-A1-r2.txt"
MODEL="D:\\Strata\\models\\llmfan46\\Qwen3.6-35B-A3B-uncensored-heretic-Q4_K_M.gguf"

{
  echo "== до старта =="
  nvidia-smi --query-gpu=memory.used,memory.free --format=csv,noheader
  "$PY" -X utf8 "$S/live_llama_128k.py" --model "$MODEL" --tag J-A1-r2-96k \
    --ctx 98304 --ncmoe 30 --ub 8192 --batch 2048 --fill 260000 --cpt 1.0 --n 256 \
    --port 8081 --timeout 7200 --server-arg=-lv --server-arg=4
  echo "rc=$?"
} > "$OUT" 2>&1
echo "written: $OUT"
grep -E "^== |\"pp\"|rc=" "$OUT" | tail -n 5
