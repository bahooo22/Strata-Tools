#!/usr/bin/env bash
# #259: llmfan Q5_K_S, окно 160k, llama форка. Прежний заход оборвался HTTP-таймаутом 3600 с
# при прогрессе 0.75 — здесь таймаут 7200, уникальный тег (r2), подрезание промпта под влезание.
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session"
OUT="$G/llmfan-160k-r2-run.txt"
MODEL="D:\\Strata\\models\\llmfan46\\Qwen3.6-35B-A3B-uncensored-heretic-Native-MTP-Preserved-Q5_K_S.gguf"

{
  echo "== до старта =="
  nvidia-smi --query-gpu=memory.used,memory.free --format=csv,noheader
  powershell -NoProfile -Command "[math]::Round((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory/1MB,1)"
  "$PY" -X utf8 "$S/live_llama_128k.py" --model "$MODEL" --tag llmfan-q5-160k-r2 \
    --ctx 163840 --ncmoe 32 --ub 2048 --batch 2048 --fill 440000 --cpt 1.0 --n 256 \
    --port 8081 --timeout 7200
  echo "live rc=$?"
  echo "== после =="
  nvidia-smi --query-gpu=memory.used --format=csv,noheader
} > "$OUT" 2>&1
echo "written: $OUT"
tail -n 25 "$OUT"
