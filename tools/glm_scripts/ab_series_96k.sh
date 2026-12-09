#!/bin/bash
# Серия A/B q36 на 96k: ATT_MB=128, NO_EXT=1, OLD_KERNELS=1. Один GPU-прогон за раз.
set -u
cd "E:/eXample/Documents/Source/Github/Strata-3060Ti/engine" || exit 1
EXE=./build/strata-q36.exe
MODEL="D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"
COMMON=(--native "$MODEL" --max-context 98304 --chunk 1024 --no-graph --kv-type q4_0
        --vram-reserve-mib 768 --mtp 0 --bench-pp 32768 --bench-tg 64)

run() {
    local tag=$1; shift
    echo "=== $tag start $(date +%H:%M:%S)"
    env "$@" "$EXE" "${COMMON[@]}" > "/e/tmp/ab_$tag.log" 2>&1
    echo "=== $tag rc=$? $(date +%H:%M:%S)"
    grep -E "bench [0-9]|hybrid experts|error|failed" "/e/tmp/ab_$tag.log" | tail -4
}

run att128 STRATA_Q36_ATT_MB=128
run noext STRATA_Q36_NO_EXT=1
run oldk STRATA_Q36_OLD_KERNELS=1
run streamall STRATA_Q36_STREAM_ALL=1
echo "=== series done $(date +%H:%M:%S)"
