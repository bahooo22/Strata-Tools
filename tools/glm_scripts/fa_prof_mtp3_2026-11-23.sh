#!/bin/bash
# 1) FA_PROF с разведённым слотом V на 160k tile4; 2) --mtp 3 (T=4) + FDEC_CHECK на q8 и q4.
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
barrier || exit 1
STRATA_Q36_FA_PROF=1 "$EXE" --model $MODEL --bench-pp 160000 --bench-tg 0 --max-context 163840 \
    --fa -2 --fa-tile 4 --super-chunk 8 --mtp 0 --prefill 2048 --vram-reserve-mib 512 \
    --att-mb 256 --kv-type q4_0 > "$OUT/fa-prof-k160-v2.log" 2>&1
echo "== prof-160k" >> "$OUT/fa-mtp3-run.log"
grep "fa-phases" "$OUT/fa-prof-k160-v2.log" | tail -1 | tr -d '\r' >> "$OUT/fa-mtp3-run.log"
barrier || exit 1
STRATA_Q36_FDEC_CHECK=1 STRATA_Q36_FDEC=1 "$EXE" --model $MODEL --bench-pp 2048 --bench-tg 32 \
    --max-context 32768 --fa -2 --fa-tile 4 --super-chunk 8 --mtp 3 --prefill 2048 \
    --vram-reserve-mib 512 --att-mb 256 --kv-type q8_0 --fdec 1 > "$OUT/fdec-mtp3-q8.log" 2>&1
echo "== mtp3-q8" >> "$OUT/fa-mtp3-run.log"
grep -E "fdec-check.*T=4|bench 0|no host" "$OUT/fdec-mtp3-q8.log" | head -4 | tr -d '\r' >> "$OUT/fa-mtp3-run.log"
barrier || exit 1
STRATA_Q36_FDEC_CHECK=1 STRATA_Q36_FDEC=1 "$EXE" --model $MODEL --bench-pp 2048 --bench-tg 32 \
    --max-context 32768 --fa -2 --fa-tile 4 --super-chunk 8 --mtp 3 --prefill 2048 \
    --vram-reserve-mib 512 --att-mb 256 --kv-type q4_0 --fdec 1 > "$OUT/fdec-mtp3-q4.log" 2>&1
echo "== mtp3-q4" >> "$OUT/fa-mtp3-run.log"
grep -E "fdec-check.*T=4|bench 0|no host" "$OUT/fdec-mtp3-q4.log" | head -4 | tr -d '\r' >> "$OUT/fa-mtp3-run.log"
echo done >> "$OUT/fa-mtp3-run.log"
