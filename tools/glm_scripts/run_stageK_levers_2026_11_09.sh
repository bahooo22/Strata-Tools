#!/usr/bin/env bash
# Рычаги C (09.11): ub 1024 при ncmoe 30; nkvo при 33; ctx-checkpoints 0 при 33.
# Модель heretic Q4_K_M, окно 96k. Каждая точка — свой CSV монитора VRAM.
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-09_session"
OUT="$G/stageK-levers.txt"
HER="D:\\Strata\\models\\llmfan46\\Qwen3.6-35B-A3B-uncensored-heretic-Q4_K_M.gguf"

monitor() {
  while true; do
    nvidia-smi --query-gpu=timestamp,memory.used,utilization.gpu,utilization.memory,power.draw --format=csv,noheader >> "$1"
    sleep 2
  done
}

run() {  # $1=ncmoe $2=ub $3=tag $4...=доп. server-arg
  local ncmoe="$1" ub="$2" tag="$3"
  shift 3
  local mon="$G/stageK-$tag-vram.csv"
  : > "$mon"
  monitor "$mon" &
  local monpid=$!
  echo "== tag=$tag extra=$* =="
  "$PY" -X utf8 "$S/live_llama_128k.py" --model "$HER" --tag "$tag" \
    --ctx 98304 --ncmoe "$ncmoe" --ub "$ub" --batch 2048 --fill 260000 --cpt 1.0 --n 128 \
    --port 8081 --timeout 7200 --server-arg=-lv --server-arg=4 "$@"
  echo "rc=$?"
  kill "$monpid" 2>/dev/null
  wait "$monpid" 2>/dev/null
  awk -F', ' '{gsub(/ MiB/,"",$2); if ($2+0>max) max=$2+0} END {printf "VRAM max=%d MiB строк=%d\n", max, NR}' "$mon"
}

{
  run 30 1024 K-lever-ub1024-ncmoe30
  run 33 2048 K-lever-nkvo-ncmoe33 --server-arg=-nkvo
  run 33 2048 K-lever-nocheck-ncmoe33 --server-arg=--ctx-checkpoints --server-arg=0
} > "$OUT" 2>&1
grep -E "^== |\"pp\"|rc=|VRAM max" "$OUT" | cut -c1-300
