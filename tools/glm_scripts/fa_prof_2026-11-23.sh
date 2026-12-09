#!/bin/bash
# FA-QB этап 0: доля K в профиле фаз (96k и 160k, tile 4) и tile4 против tile0 на 160k.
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
run() {  # name ctx pp tile
    local name=$1 ctx=$2 pp=$3 tile=$4
    barrier || return 1
    STRATA_Q36_FA_PROF=1 "$EXE" --model $MODEL --bench-pp $pp --bench-tg 0 --max-context $ctx \
        --fa -2 --fa-tile $tile --super-chunk 8 --mtp 0 --prefill 2048 --vram-reserve-mib 512 \
        --att-mb 256 --kv-type q4_0 > "$OUT/fa-prof-$name.log" 2>&1
    echo "== $name" >> "$OUT/fa-prof-run.log"
    grep -E "fa-phases|bench 0" "$OUT/fa-prof-$name.log" | tr -d '\r' >> "$OUT/fa-prof-run.log"
}
: > "$OUT/fa-prof-run.log"
run k96-t4 98304 96000 4
run k160-t4 163840 160000 4
run k160-t0 163840 160000 0
echo done >> "$OUT/fa-prof-run.log"
