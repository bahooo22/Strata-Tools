#!/bin/bash
# P0 шаг 2: --mtp 4..7 с FDEC (гейт T<=8), q4_0; чек на каждой точке.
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
for d in 4 5 6 7; do
    barrier || exit 1
    STRATA_Q36_FDEC=1 STRATA_Q36_FDEC_CHECK=1 "$EXE" --model $MODEL --bench-pp 2048 --bench-tg 32 \
        --max-context 32768 --fa -2 --fa-tile 4 --super-chunk 8 --mtp $d --prefill 2048 \
        --vram-reserve-mib 512 --att-mb 256 --kv-type q4_0 --fdec 1 > "$OUT/mtp$d-fdec.log" 2>&1
    echo "== mtp$d+fdec" >> "$OUT/mtp4-7-fdec-run.log"
    grep -E "bench 0|no host|error" "$OUT/mtp$d-fdec.log" | head -2 | tr -d '\r' >> "$OUT/mtp4-7-fdec-run.log"
    grep "fdec-check" "$OUT/mtp$d-fdec.log" | grep "T=$((d+1))" | head -2 | tr -d '\r' >> "$OUT/mtp4-7-fdec-run.log"
done
echo done >> "$OUT/mtp4-7-fdec-run.log"
