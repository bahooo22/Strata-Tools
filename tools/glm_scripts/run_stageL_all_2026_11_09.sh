#!/usr/bin/env bash
# Серия L (09.11): автономная GPU-очередь. Все прогоны подряд, лог + JSONL результатов.
#  1) копия KAT IQ4_XS с G: (HDD) на D: (SSD) — замеры с HDD недействительны;
#  2) KAT 128k, ncmoe 32 и 30 (pinned, -fa on, ub 2048);
#  3) heretic Q4_K_M 128k, ncmoe 33, -fa off (пара к -fa on для вклада FA);
#  4) SHA MTP 0 vs 2 и контроль 0 vs 0 (4k, Страта, build main).
# Завершается маркером STAGEL_DONE в логе.
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-09_session"
LOG="$G/stageL-runs-2026-11-09.log"
R="$G/stageL-results.jsonl"
SHA_DIR="$G/sha-mtp"
KAT_SRC="D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"
KAT_DST="D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"
HAU="D:\\Strata\\models\\HauhauCS\\Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive-IQ4_XS.gguf"
HER="D:\\Strata\\models\\llmfan46\\Qwen3.6-35B-A3B-uncensored-heretic-Q4_K_M.gguf"
EXE="C:/Projects/Strata-3060Ti/engine/build/strata-q36.exe"

mkdir -p "$SHA_DIR"
: > "$R"
monitor() { while true; do nvidia-smi --query-gpu=timestamp,memory.used,utilization.gpu,power.draw --format=csv,noheader >> "$1"; sleep 2; done; }

step() { echo "=== $(date +%H:%M:%S) $* ==="; }

vram_of() { awk -F', ' '{gsub(/ MiB/,"",$2); if ($2+0>max) max=$2+0} END {printf "%d", max}' "$1"; }

llama_run() {  # $1=model-bash-escaped $2=ncmoe $3=tag; остальные аргументы — в переменной EXTRA
  local mon="$G/stageL-$3-vram.csv"; : > "$mon"; monitor "$mon" & local mp=$!
  step "llama $3 ncmoe=$2"
  local out
  out=$("$PY" -X utf8 "$S/live_llama_128k.py" --model "$1" --tag "L-$3" --ctx 131072 --ncmoe "$2" \
        --ub 2048 --batch 2048 --fill 380000 --cpt 1.0 --n 128 --port 8081 --timeout 7200 \
        --server-arg=-lv --server-arg=4 ${EXTRA:-} 2>&1 | tail -1)
  echo "$out"
  kill "$mp" 2>/dev/null; wait "$mp" 2>/dev/null
  local vmax; vmax=$(vram_of "$mon")
  printf '%s\n' "$out" > "$G/stageL-$3.out"
  echo "{\"stage\":\"$3\",\"ncmoe\":$2,\"vram_max_mib\":$vmax,\"reserve_mib\":$((8192-vmax)),\"out\":\"$G/stageL-$3.out\"}" >> "$R"
  echo "VRAM max=$vmax MiB"
}

{
step "START series L"
if [ ! -f "$KAT_DST" ]; then
  step "copy KAT IQ4_XS G:->D: (19.2 GB)"
  mkdir -p "$(dirname "$KAT_DST")"
  cp "$KAT_SRC" "$KAT_DST" && echo "copied $(stat -c %s "$KAT_DST") bytes"
else
  echo "KAT copy already present: $(stat -c %s "$KAT_DST") bytes"
fi
KAT_D="D:\\Strata\\models\\katcoder\\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"

EXTRA=""
llama_run "$KAT_D" 32 L-kat-128-32
llama_run "$KAT_D" 30 L-kat-128-30
EXTRA="--server-arg=-fa --server-arg=off"
llama_run "$HER" 33 L-heretic-128-nofa
EXTRA=""

step "SHA MTP 0 vs 0 (control)"
"$PY" -X utf8 "$S/sha_mtp_0_vs_2_2026_11_09.py" "$EXE" "$SHA_DIR" control 2>&1 | tee "$SHA_DIR/sha-control.txt" | tail -6
step "SHA MTP 0 vs 2"
"$PY" -X utf8 "$S/sha_mtp_0_vs_2_2026_11_09.py" "$EXE" "$SHA_DIR" 0v2 2>&1 | tee "$SHA_DIR/sha-0v2.txt" | tail -6

step "ALL RUNS FINISHED"
} 2>&1 | tee -a "$LOG"

echo "STAGEL_DONE $(date -u +%FT%TZ)" | tee -a "$LOG"
