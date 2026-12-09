#!/usr/bin/env bash
# Добор аудита 128k: KAT IQ4_XS при ncmoe 30 и 32 (путь модели исправлен на G:).
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-09_session"
OUT="$G/stageK-128k-kat-audit.txt"
KAT="G:\\Strata+Llama\\Models\\katcoder\\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"

monitor() { while true; do nvidia-smi --query-gpu=timestamp,memory.used,utilization.gpu,power.draw --format=csv,noheader >> "$1"; sleep 2; done; }

run() {  # $1=model $2=ncmoe $3=tag
  local mon="$G/stageK-$3-vram.csv"; : > "$mon"; monitor "$mon" & local mp=$!
  echo "== tag=$3 ncmoe=$2 =="
  "$PY" -X utf8 "$S/live_llama_128k.py" --model "$1" --tag "$3" --ctx 131072 --ncmoe "$2" \
    --ub 2048 --batch 2048 --fill 380000 --cpt 1.0 --n 128 --port 8081 --timeout 7200 \
    --server-arg=-lv --server-arg=4
  echo "rc=$?"; kill "$mp" 2>/dev/null; wait "$mp" 2>/dev/null
  awk -F', ' '{gsub(/ MiB/,"",$2); if ($2+0>max) max=$2+0} END {printf "VRAM max=%d MiB\n", max}' "$mon"
}

{
  run "$KAT" 30 K-128-kat30
  run "$KAT" 32 K-128-kat32
} > "$OUT" 2>&1
grep -E "^== |\"pp\"|VRAM max" "$OUT" | cut -c1-260
