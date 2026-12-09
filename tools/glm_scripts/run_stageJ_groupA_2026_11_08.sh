#!/usr/bin/env bash
# Этап J, группа A: одно окно на точку при неизменном промпте 260 000 символов (86 558 токенов).
# A1 98 304 (контроль сегодняшнего состояния), A2 110 592, A3 122 880, A4 131 072 (66 % заполнения).
# Флаги базового набора: ncmoe 30, -ub 8192 (флаг-декорация при -b 2048), -b 2048, -fa on, q4_0 KV,
# --load-mode none, ответ 256, -lv 4 (иначе журнал не покажет ни n_ubatch, ни аллокаций KV).
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session"
OUT="$G/stageJ-groupA-run.txt"
MODEL="D:\\Strata\\models\\llmfan46\\Qwen3.6-35B-A3B-uncensored-heretic-Q4_K_M.gguf"

run() {  # $1=ctx $2=tag
  echo "== $2 ctx=$1 =="
  "$PY" -X utf8 "$S/live_llama_128k.py" --model "$MODEL" --tag "$2" \
    --ctx "$1" --ncmoe 30 --ub 8192 --batch 2048 --fill 260000 --cpt 1.0 --n 256 \
    --port 8081 --timeout 7200 --server-arg=-lv --server-arg=4
  echo "rc=$?"
}

{
  echo "== до старта =="
  nvidia-smi --query-gpu=memory.used,memory.free --format=csv,noheader
  run 98304  "J-A1-96k"
  run 110592 "J-A2-110k"
  run 122880 "J-A3-122k"
  run 131072 "J-A4-128k"
  echo "== после =="
  nvidia-smi --query-gpu=memory.used --format=csv,noheader
} > "$OUT" 2>&1
echo "written: $OUT"
grep -E "^== |\"pp\"|rc=" "$OUT" | tail -n 12
