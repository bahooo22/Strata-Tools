#!/usr/bin/env bash
# #259: HauhauCS llama 64k и 80k с ncmoe 30 — для однородности с 96k, где 28 упёрся в VRAM.
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session"
OUT="$G/hauhaucs-llama30-64-80-run.txt"
MODEL="D:\\Strata\\models\\HauhauCS\\Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive-IQ4_XS.gguf"

{
  echo "== до старта =="
  nvidia-smi --query-gpu=memory.used,memory.free --format=csv,noheader
  "$PY" -X utf8 "$S/llama_grid.py" --family hauhaucs-llama30 --model "$MODEL" \
    --windows 64k,80k --ncmoe 30 --ub 2048 --gen 256 --port 8081
  echo "grid rc=$?"
  echo "== журнал =="
  cat "$G/grid-hauhaucs-llama30-2026-11-08.jsonl" 2>/dev/null
  echo "== после =="
  nvidia-smi --query-gpu=memory.used --format=csv,noheader
} > "$OUT" 2>&1
echo "written: $OUT"
tail -n 20 "$OUT"
