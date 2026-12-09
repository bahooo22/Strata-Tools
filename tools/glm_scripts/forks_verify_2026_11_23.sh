#!/usr/bin/env bash
# Третий проход по форкам: (1) честная раскладка каждого репозитория, (2) свои файлы с учётом раскладки,
# (3) живой код у самых дорогих находок агентов, чтобы не оставлять их слов за факты.
set -u
FR="/g/Research/forks"
OURS="/c/Projects/Strata-3060Ti/engine"
OUT="/e/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-23_session/forks-verify-2026-11-23.txt"
LIST="XeStrata Strata-V100 Lamina Strata-CacheKV-kinoyu 4gbVramStrata StrataPool StrataGP"

src_root() {  # где у репозитория исходники движка: engine/src или src
    if [ -d "$1/engine/src" ]; then echo "engine/src"; elif [ -d "$1/src" ]; then echo "src"; else echo "-"; fi
}

: > "$OUT"
echo "== 1. раскладка и объём исходников ==" >> "$OUT"
printf '%-24s %-12s %-8s %s\n' fork src_root files_tip "engine/src(наше)=$(find "$OURS/engine/src" -type f \( -name '*.cu' -o -name '*.cpp' -o -name '*.cuh' -o -name '*.hpp' \) 2>/dev/null | grep -vc -e inkling2 -e /sycl/ -e /metal/)" >> "$OUT"
for f in $LIST; do
    d="$FR/$f"; sr=$(src_root "$d")
    n=$(cd "$d" 2>/dev/null && find "$sr" -type f \( -name '*.cu' -o -name '*.cpp' -o -name '*.cuh' -o -name '*.hpp' \) 2>/dev/null | grep -v -e inkling2 -e /sycl/ -e /metal/ | wc -l)
    printf '%-24s %-12s %-8s\n' "$f" "$sr" "$n" >> "$OUT"
done

echo >> "$OUT"
echo "== 2. есть ли у форков свой qwen35 / fourgbvram путь (наш класс моделей) ==" >> "$OUT"
for f in $LIST; do
    d="$FR/$f"; sr=$(src_root "$d")
    q=$(cd "$d" 2>/dev/null && ls "$sr"/qwen35 2>/dev/null | wc -l)
    g=$(cd "$d" 2>/dev/null && ls "$sr"/fourgbvram 2>/dev/null | wc -l)
    printf '%-24s src_root=%-11s qwen35-файлов=%-4s fourgbvram-файлов=%s\n' "$f" "$sr" "$q" "$g" >> "$OUT"
done
echo "-- наш список qwen35 для сравнения --" >> "$OUT"
ls -1 "$OURS/engine/src/qwen35" 2>/dev/null >> "$OUT"
echo "-- StrataGP qwen35 --" >> "$OUT"
ls -1 "$FR/StrataGP/src/qwen35" 2>/dev/null >> "$OUT"
echo "-- 4gbVramStrata qwen35 (если есть) и fourgbvram --" >> "$OUT"
ls -1 "$FR/4gbVramStrata/src/qwen35" 2>/dev/null | head -12 >> "$OUT"
ls -1 "$FR/4gbVramStrata/src/fourgbvram" 2>/dev/null | head -25 >> "$OUT"

echo >> "$OUT"
echo "== 3. FATTN / FDEC / KV_MMA / KV_REG в 4gbVramStrata: живой код и пороги ==" >> "$OUT"
grep -rn -e "STRATA_FATTN" -e "STRATA_FDEC" "$FR/4gbVramStrata/src" 2>/dev/null | head -12 >> "$OUT"
grep -rn -e "STRATA_KV_MMA" -e "STRATA_KV_REG" "$FR/4gbVramStrata/src" 2>/dev/null | head -8 >> "$OUT"
echo "-- контекст FDEC (что за 4096 и что за ядро) --" >> "$OUT"
grep -rn -A3 -B3 "STRATA_FDEC" "$FR/4gbVramStrata/src" 2>/dev/null | head -40 >> "$OUT"

echo >> "$OUT"
echo "== 4. VMM host-fallback в 4gbVramStrata: cuMemCreate/CU_MEM_LOCATION_TYPE_HOST ==" >> "$OUT"
grep -rn -e "cuMemCreate" -e "CU_MEM_LOCATION_TYPE_HOST" -e "kHostKvFallback" "$FR/4gbVramStrata/src" "$FR/4gbVramStrata/include" 2>/dev/null | head -12 >> "$OUT"

echo >> "$OUT"
echo "== 5. FREEZE_EXPERTS и MMQ_TAB_PICK (детерминизм и LDG.CONSTANT) ==" >> "$OUT"
grep -rn -e "STRATA_FREEZE_EXPERTS" -e "MMQ_TAB_PICK" "$FR/4gbVramStrata/src" 2>/dev/null | head -10 >> "$OUT"

echo >> "$OUT"
echo "== 6. StrataGP: Q36_STATS / REBALANCE_EVERY / PROMPT_SWAPS - существует ли код ==" >> "$OUT"
grep -rn -e "STRATA_Q36_STATS" -e "STRATA_Q36_REBALANCE_EVERY" -e "STRATA_Q36_PROMPT_SWAPS" "$FR/StrataGP/src" 2>/dev/null | head -10 >> "$OUT"

echo >> "$OUT"
echo "== 7. CacheKV-kinoyu: tier order + admit (реализация в заголовках?) ==" >> "$OUT"
grep -rn -e "conversation-cache-tier-order" -e "conversation_memory_admit" -e "STRATA_DISK_CACHE_ASYNC" \
    "$FR/Strata-CacheKV-kinoyu/engine/src" "$FR/Strata-CacheKV-kinoyu/engine/include" 2>/dev/null | head -12 >> "$OUT"

echo >> "$OUT"
echo "== 8. StrataPool: ring_budget_slots и windows pin-room ==" >> "$OUT"
grep -rn -e "ring_budget_slots" -e "STRATA_POOL_PIN_GIB" -e "pin_room" "$FR/StrataPool/engine/src" 2>/dev/null | head -12 >> "$OUT"

echo >> "$OUT"
echo "== 9. есть ли NVML в этих форках (против идеи poog26) ==" >> "$OUT"
for f in 4gbVramStrata StrataPool StrataGP Strata-CacheKV-kinoyu; do
    printf '%-24s ' "$f" >> "$OUT"
    grep -rl "nvml" "$FR/$f/src" "$FR/$f/engine/src" "$FR/$f/include" "$FR/$f/engine/include" 2>/dev/null | wc -l >> "$OUT"
done

cat "$OUT"
