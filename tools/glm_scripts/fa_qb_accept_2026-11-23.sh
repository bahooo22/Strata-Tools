#!/bin/bash
# FA-QB приёмка: A) QB=0 гейт на 160k, B) QB=1 на 160k, C) QB=1 на 32k. q4_0 KV, FA -2 tile 4.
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
run() {  # name qb ctx pp
    local name=$1 qb=$2 ctx=$3 pp=$4
    barrier || return 1
    local envs=""
    [ "$qb" = "1" ] && envs="STRATA_Q36_FA_QB=1"
    env $envs "$EXE" --model $MODEL --bench-pp $pp --bench-tg 200 --max-context $ctx \
        --fa -2 --fa-tile 4 --super-chunk 8 --mtp 0 --prefill 2048 --vram-reserve-mib 512 \
        --att-mb 256 --kv-type q4_0 > "$OUT/faqb-$name.log" 2>&1
    echo "== $name" >> "$OUT/faqb-run.log"
    grep -E "bench [01]|fa-qb|knob --fa = " "$OUT/faqb-$name.log" | tr -d '\r' >> "$OUT/faqb-run.log"
}
: > "$OUT/faqb-run.log"
run gate0 0 163840 160000
run qb1-160k 1 163840 160000
run qb1-32k 1 32768 32000
echo done >> "$OUT/faqb-run.log"
