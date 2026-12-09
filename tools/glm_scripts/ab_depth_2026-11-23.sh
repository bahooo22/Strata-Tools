#!/bin/bash
# A/B причинности 704->618: три конфигурации staging на 160k/q8_0+FDEC (пара влезает только на 160k).
# A1 default (пара, глубина 2), A2 пара+STRATA_Q36_STREAM_DEPTH=1, A3 STAGING_ONE (один буфер, глубина 1).
set -u
OUT=/e/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-23_session
EXE=/f/tmp/sync0218-build-strata/strata-q36.exe
MODEL=D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf
COMMON="--model $MODEL --bench-pp 160000 --bench-tg 200 --max-context 163840 --fa -2 --fa-tile 4 --super-chunk 8 --mtp 0 --prefill 2048 --vram-reserve-mib 512 --att-mb 256 --kv-type q8_0 --fdec 1"
barrier() {
    taskkill //F //IM strata-q36.exe >/dev/null 2>&1
    for i in $(seq 1 60); do
        u=$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits 2>/dev/null)
        f=$(powershell -NoProfile -Command '(Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory/1MB' 2>/dev/null | tail -1 | tr -d '\r' | tr ',' '.')
        ok=$(awk -v f="$f" -v u="$u" 'BEGIN{print (f>20 && u<50)?1:0}' 2>/dev/null)
        [ "$ok" = "1" ] && return 0
        sleep 5
    done
    echo "barrier timeout" >&2
    return 1
}
run() {  # name env...
    local name=$1; shift
    barrier || return 1
    echo "== $name" >> "$OUT/ab-depth-run.log"
    env "$@" "$EXE" $COMMON > "$OUT/ab-depth-$name.log" 2>&1
    grep -E "bench|staging" "$OUT/ab-depth-$name.log" | tr -d '\r' >> "$OUT/ab-depth-run.log"
}
: > "$OUT/ab-depth-run.log"
run a1-default STRATA_Q36_FDEC=1
run a2-depth1 STRATA_Q36_FDEC=1 STRATA_Q36_STREAM_DEPTH=1
run a3-one STRATA_Q36_FDEC=1 STRATA_Q36_STAGING_ONE=1
echo "done" >> "$OUT/ab-depth-run.log"
