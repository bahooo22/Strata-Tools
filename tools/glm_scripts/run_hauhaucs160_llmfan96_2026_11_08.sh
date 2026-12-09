#!/usr/bin/env bash
# #259: две оставшиеся точки — HauhauCS 160k (ncmoe 32) и llmfan Q5 96k (повтор в текущем состоянии).
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session"
OUT="$G/hauhaucs160-llmfan96-run.txt"
HMODEL="D:\\Strata\\models\\HauhauCS\\Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive-IQ4_XS.gguf"
LMODEL="D:\\Strata\\models\\llmfan46\\Qwen3.6-35B-A3B-uncensored-heretic-Native-MTP-Preserved-Q5_K_S.gguf"

{
  echo "== до старта =="
  nvidia-smi --query-gpu=memory.used,memory.free --format=csv,noheader
  echo "== HauhauCS 160k, ncmoe 32 =="
  "$PY" -X utf8 "$S/llama_grid.py" --family hauhaucs-llama32 --model "$HMODEL" \
    --windows 160k --ncmoe 32 --ub 2048 --gen 256 --port 8081
  echo "hauhau rc=$?"
  echo "== llmfan Q5 96k, ncmoe 30, ub 8192 (повтор) =="
  "$PY" -X utf8 "$S/llama_grid.py" --family llmfan-q5-96k-r3 --model "$LMODEL" \
    --windows 96k --ncmoe 30 --ub 8192 --gen 256 --port 8081
  echo "llmfan rc=$?"
  echo "== журналы =="
  tail -n 3 "$G/grid-hauhaucs-llama32-2026-11-08.jsonl" 2>/dev/null
  tail -n 3 "$G/grid-llmfan-q5-96k-r3-2026-11-08.jsonl" 2>/dev/null
  echo "== после =="
  nvidia-smi --query-gpu=memory.used --format=csv,noheader
} > "$OUT" 2>&1
echo "written: $OUT"
tail -n 25 "$OUT"
