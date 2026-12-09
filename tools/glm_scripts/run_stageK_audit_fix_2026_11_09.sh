#!/usr/bin/env bash
# Добор аудита: KAT и HauhauCS при ncmoe 32 (при 30 запас VRAM ~780 МиБ < 1 ГиБ).
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-09_session"
OUT="$G/stageK-audit-fix.txt"
KAT="G:\\Strata+Llama\\Models\\katcoder\\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"
HAU="D:\\Strata\\models\\HauhauCS\\Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive-IQ4_XS.gguf"

monitor() {
  while true; do
    nvidia-smi --query-gpu=timestamp,memory.used,utilization.gpu,utilization.memory,power.draw --format=csv,noheader >> "$1"
    sleep 2
  done
}

run() {  # $1=model $2=ncmoe $3=tag
  local mon="$G/stageK-$3-vram.csv"
  : > "$mon"
  monitor "$mon" &
  local monpid=$!
  echo "== tag=$3 ncmoe=$2 =="
  "$PY" -X utf8 "$S/live_llama_128k.py" --model "$1" --tag "$3" \
    --ctx 98304 --ncmoe "$2" --ub 2048 --batch 2048 --fill 260000 --cpt 1.0 --n 128 \
    --port 8081 --timeout 7200 --server-arg=-lv --server-arg=4
  echo "rc=$?"
  kill "$monpid" 2>/dev/null
  wait "$monpid" 2>/dev/null
  awk -F', ' '{gsub(/ MiB/,"",$2); if ($2+0>max) max=$2+0} END {printf "VRAM max=%d MiB строк=%d\n", max, NR}' "$mon"
}

{
  run "$KAT" 32 K-audit-kat32
  run "$HAU" 32 K-audit-hauhau32
} > "$OUT" 2>&1
grep -E "^== |\"pp\"|rc=|VRAM max" "$OUT" | cut -c1-300
