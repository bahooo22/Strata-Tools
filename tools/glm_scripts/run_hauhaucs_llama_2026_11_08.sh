#!/usr/bin/env bash
# #259: замеры llama для роли general (HauhauCS IQ4_XS) на 64k и 96k.
# Один GPU-прогон: перед стартом печатаем карту, после — журнал и размер JSONL.
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session"
OUT="$G/hauhaucs-llama-run.txt"
MODEL="D:\\Strata\\models\\HauhauCS\\Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive-IQ4_XS.gguf"

{
  echo "== до старта =="
  nvidia-smi --query-gpu=memory.used,memory.free --format=csv,noheader
  echo "== HauhauCS llama 64k/96k: ncmoe 28, ub 2048, ответ 256 =="
  "$PY" -X utf8 "$S/llama_grid.py" --family hauhaucs-llama --model "$MODEL" \
    --windows 64k,96k --ncmoe 28 --ub 2048 --gen 256 --port 8081
  echo "grid rc=$?"
  echo "== журнал =="
  sed -n '1,12p' "$G/grid-hauhaucs-llama-2026-11-08.jsonl" 2>/dev/null || echo "журнала нет"
  echo "== после =="
  nvidia-smi --query-gpu=memory.used --format=csv,noheader
} > "$OUT" 2>&1
echo "written: $OUT"
tail -n 30 "$OUT"
