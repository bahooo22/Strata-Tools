#!/usr/bin/env bash
# Серия K (09.11): VRAM-аудит 4 моделей на 96k, Q5 при ncmoe 33, порог 31/32, окна 110k/122k.
# Каждая точка — свой CSV монитора nvidia-smi (каждые 2 с) и лог -lv 4.
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-09_session"
OUT="$G/stageK-series.txt"
mkdir -p "$G"

KAT="G:\\Strata+Llama\\Models\\katcoder\\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"
HAU="D:\\Strata\\models\\HauhauCS\\Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive-IQ4_XS.gguf"
Q5="D:\\Strata\\models\\llmfan46\\Qwen3.6-35B-A3B-uncensored-heretic-Native-MTP-Preserved-Q5_K_S.gguf"
HER="D:\\Strata\\models\\llmfan46\\Qwen3.6-35B-A3B-uncensored-heretic-Q4_K_M.gguf"

monitor() {  # $1=файл CSV
  while true; do
    nvidia-smi --query-gpu=timestamp,memory.used,utilization.gpu,utilization.memory,power.draw,temperature.gpu --format=csv,noheader >> "$1"
    sleep 2
  done
}

run() {  # $1=model $2=ctx $3=fill $4=ncmoe $5=tag
  local mon="$G/stageK-$5-vram.csv"
  : > "$mon"
  monitor "$mon" &
  local monpid=$!
  echo "== model=$5 ctx=$2 fill=$3 ncmoe=$4 =="
  "$PY" -X utf8 "$S/live_llama_128k.py" --model "$1" --tag "$5" \
    --ctx "$2" --ncmoe "$4" --ub 2048 --batch 2048 --fill "$3" --cpt 1.0 --n 128 \
    --port 8081 --timeout 7200 --server-arg=-lv --server-arg=4
  echo "rc=$?"
  kill "$monpid" 2>/dev/null
  wait "$monpid" 2>/dev/null
  awk -F', ' '{gsub(/ MiB/,"",$2); if ($2+0>max) max=$2+0} END {printf "VRAM max=%d MiB строк=%d\n", max, NR}' "$mon"
}

{
  run "$KAT" 98304 260000 30 K-audit-kat30
  run "$HAU" 98304 260000 30 K-audit-hauhau30
  run "$Q5"  98304 260000 30 K-audit-q5-30
  run "$HER" 98304 260000 33 K-audit-heretic33
  run "$Q5"  98304 260000 33 K-q5-33
  run "$HER" 98304 260000 31 K-heretic31
  run "$HER" 98304 260000 32 K-heretic32
  run "$HER" 110592 330000 33 K-heretic110k
  run "$HER" 122880 370000 33 K-heretic122k
} > "$OUT" 2>&1
grep -E "^== |\"pp\"|rc=|VRAM max" "$OUT" | cut -c1-300
