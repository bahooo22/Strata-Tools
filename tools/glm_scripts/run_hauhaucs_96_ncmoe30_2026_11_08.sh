#!/usr/bin/env bash
# #259: 96k HauhauCS llama с ncmoe 30 — при 28 карта была занята на 7969/8192 МиБ и pp упал до 270.75.
# Один GPU-прогон. Тег другой (hauhaucs-llama30), чтобы не затереть первичник точки с 28.
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session"
OUT="$G/hauhaucs-llama96-ncmoe30-run.txt"
MODEL="D:\\Strata\\models\\HauhauCS\\Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive-IQ4_XS.gguf"

{
  echo "== до старта =="
  nvidia-smi --query-gpu=memory.used,memory.free --format=csv,noheader
  echo "== HauhauCS llama 96k: ncmoe 30, ub 2048 =="
  "$PY" -X utf8 "$S/llama_grid.py" --family hauhaucs-llama30 --model "$MODEL" \
    --windows 96k --ncmoe 30 --ub 2048 --gen 256 --port 8081
  echo "grid rc=$?"
  echo "== журнал =="
  cat "$G/grid-hauhaucs-llama30-2026-11-08.jsonl" 2>/dev/null || echo "журнала нет"
  echo "== пик VRAM по журналу сервера =="
  grep -iE "CUDA0 model buffer|KV self size|graph splits|offloaded" E:/tmp/llama-hauhaucs-llama30-96k-p1.log 2>/dev/null | head -n 8
  echo "== после =="
  nvidia-smi --query-gpu=memory.used --format=csv,noheader
} > "$OUT" 2>&1
echo "written: $OUT"
tail -n 20 "$OUT"
