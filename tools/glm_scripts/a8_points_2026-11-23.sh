#!/bin/bash
set -u
OUT=/e/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-23_session
EXE=/f/tmp/sync0218-build-strata/strata-q36.exe
MODEL=D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf
barrier() {
    taskkill //F //IM strata-q36.exe >/dev/null 2>&1
    for i in $(seq 1 60); do
        u=$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits 2>/dev/null)
        f=$(powershell -NoProfile -Command '(Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory/1MB' 2>/dev/null | tail -1 | tr -d '\r' | tr ',' '.')
        ok=$(awk -v f="$f" -v u="$u" 'BEGIN{print (f>20 && u<50)?1:0}' 2>/dev/null)
        [ "$ok" = "1" ] && return 0
        sleep 5
    done
    return 1
}
run() {  # name rebal swaps
    barrier || exit 1
    env STRATA_Q36_REBALANCE=$2 STRATA_Q36_SWAPS=$3 "$EXE" --model $MODEL --bench-pp 160000 --bench-tg 200 \
        --max-context 163840 --fa -2 --fa-tile 4 --super-chunk 8 --mtp 0 --prefill 2048 \
        --vram-reserve-mib 512 --att-mb 256 --kv-type q4_0 > "$OUT/a8-$1.log" 2>&1
    echo "== $1" >> "$OUT/a8-points.log"
    grep -E "bench [01]|knob --rebalance|knob --swaps" "$OUT/a8-$1.log" | tr -d '\r' >> "$OUT/a8-points.log"
}
: > "$OUT/a8-points.log"
run r16s16 16 16
run r16s8 16 8
echo done >> "$OUT/a8-points.log"
