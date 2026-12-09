#!/usr/bin/env bash
# Повтор точки 66k после прогрева page cache модели (standby 20.4 ГиБ).
# Флаги те же: ncmoe 30, -b 2048, -ub 2048, -lv 4, --load-mode none.
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session"
OUT="$G/stageJ-length-curve-warm.txt"
MODEL="D:\\Strata\\models\\llmfan46\\Qwen3.6-35B-A3B-uncensored-heretic-Q4_K_M.gguf"

{
  echo "== fill=180000 tag=J-len-66k-warm =="
  "$PY" -X utf8 "$S/live_llama_128k.py" --model "$MODEL" --tag J-len-66k-warm \
    --ctx 98304 --ncmoe 30 --ub 2048 --batch 2048 --fill 180000 --cpt 1.0 --n 128 \
    --port 8081 --timeout 5400 --server-arg=-lv --server-arg=4
  echo "rc=$?"
} > "$OUT" 2>&1
grep -E "^== |\"pp\"|rc=" "$OUT" | cut -c1-300
