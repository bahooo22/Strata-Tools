#!/usr/bin/env bash
# Точка 44k с ncmoe 36 (больше экспертов на CPU -> меньше VRAM) под мониторингом nvidia-smi.
# Контроль: та же точка с ncmoe 30 дала 448.01 pp (stageJ-length-curve.txt).
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session"
OUT="$G/stageJ-vram-ncmoe36.txt"
MON="$G/stageJ-vram-ncmoe36-monitor.csv"
MODEL="D:\\Strata\\models\\llmfan46\\Qwen3.6-35B-A3B-uncensored-heretic-Q4_K_M.gguf"

monitor() {
  while true; do
    nvidia-smi --query-gpu=timestamp,memory.used,utilization.gpu,utilization.memory,power.draw,temperature.gpu,clocks.current.graphics --format=csv,noheader >> "$MON"
    sleep 2
  done
}

: > "$MON"
monitor &
MONPID=$!

{
  echo "== fill=120000 tag=J-ncmoe36-44k =="
  "$PY" -X utf8 "$S/live_llama_128k.py" --model "$MODEL" --tag J-ncmoe36-44k \
    --ctx 98304 --ncmoe 36 --ub 2048 --batch 2048 --fill 120000 --cpt 1.0 --n 128 \
    --port 8081 --timeout 5400 --server-arg=-lv --server-arg=4
  echo "rc=$?"
} > "$OUT" 2>&1

kill "$MONPID" 2>/dev/null
wait "$MONPID" 2>/dev/null

grep -E "^== |\"pp\"|rc=" "$OUT" | cut -c1-300
echo "--- VRAM min/max по монитору ---"
awk -F', ' 'NR>1 {gsub(/ MiB/,"",$2); if ($2+0>max) max=$2+0; if (min=="" || $2+0<min) min=$2+0} END {printf "min=%d MiB max=%d MiB строк=%d\n", min, max, NR}' "$MON"
