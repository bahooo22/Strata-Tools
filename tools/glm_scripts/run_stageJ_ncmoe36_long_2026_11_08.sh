#!/usr/bin/env bash
# Точки 66k и 86k с ncmoe 36 под мониторингом VRAM.
# Контроль: ncmoe 30 дал 115.74 (66k) и 60.65 (86k).
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session"
OUT="$G/stageJ-ncmoe36-long.txt"
MON="$G/stageJ-ncmoe36-long-monitor.csv"
MODEL="D:\\Strata\\models\\llmfan46\\Qwen3.6-35B-A3B-uncensored-heretic-Q4_K_M.gguf"

monitor() {
  while true; do
    nvidia-smi --query-gpu=timestamp,memory.used,utilization.gpu,utilization.memory,power.draw,temperature.gpu,clocks.current.graphics --format=csv,noheader >> "$MON"
    sleep 2
  done
}

run() {  # $1=fill $2=tag
  echo "== fill=$1 tag=$2 =="
  "$PY" -X utf8 "$S/live_llama_128k.py" --model "$MODEL" --tag "$2" \
    --ctx 98304 --ncmoe 36 --ub 2048 --batch 2048 --fill "$1" --cpt 1.0 --n 128 \
    --port 8081 --timeout 5400 --server-arg=-lv --server-arg=4
  echo "rc=$?"
}

: > "$MON"
monitor &
MONPID=$!
{
  run 180000 J-ncmoe36-66k
  run 260000 J-ncmoe36-86k
} > "$OUT" 2>&1
kill "$MONPID" 2>/dev/null
wait "$MONPID" 2>/dev/null

grep -E "^== |\"pp\"|rc=" "$OUT" | cut -c1-300
echo "--- VRAM max по монитору ---"
awk -F', ' '{gsub(/ MiB/,"",$2); if ($2+0>max) max=$2+0} END {printf "max=%d MiB строк=%d\n", max, NR}' "$MON"
