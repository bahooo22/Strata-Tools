#!/bin/bash
# Быстрая 128k-сетка llama KAT IQ4_XS: контроль, ncmoe 32, ub 4096.
set -u
ROOT="E:/eXample/Documents/Source/Github/Strata-3060Ti"
PY="$ROOT/engine/.venv/Scripts/python.exe"
BENCH="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/bench_dialog.py"
MODEL="D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"
run() {
    local ncmoe=$1 ub=$2
    echo "=== 128k llama ncmoe=$ncmoe ub=$ub start $(date +%H:%M:%S)"
    "$PY" "$BENCH" --model "$MODEL" --ctx 131072 --ncmoe "$ncmoe" --ub "$ub" \
        --fill 122880 --n 256 --tag "llama128-ncmoe$ncmoe-ub$ub" 2>&1 | tail -5
    echo "=== rc=$? $(date +%H:%M:%S)"
}
run 30 2048
run 32 2048
run 30 4096
echo "=== 128k series done $(date +%H:%M:%S)"
