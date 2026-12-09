#!/usr/bin/env bash
# Второй проход по форкам: читаем КОД у конкретных ключей, чтобы отсечь ложные «уникальности»
# (часть ключей XeStrata/V100 - просто старые имена, удалённые апстримом, а не новые оптимизации).
set -u
FR="/g/Research/forks"
OUT="/e/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-23_session/forks-code-2026-11-23.txt"
: > "$OUT"

show() {  # $1 = fork, $2.. = ключи
    local d="$FR/$1"; shift
    echo "########## $1 ##########" >> "$OUT"
    for k in "$@"; do
        echo "--- $k ---" >> "$OUT"
        grep -rn "\"$k\"\|$k\"" "$d/engine/src" "$d/engine/include" 2>/dev/null \
            | grep -v -e inkling2 -e /sycl/ -e /metal/ | head -6 >> "$OUT"
    done
}

echo "########## StrataGP: семейство Q36 (тот же класс моделей, что у нас) ##########" >> "$OUT"
show StrataGP STRATA_Q36_PCIE_AUTO_STEP STRATA_Q36_PROMPT_SWAPS STRATA_Q36_REBALANCE_EVERY \
     STRATA_Q36_SER_TABLE STRATA_Q36_ONE_TOKEN_CPU STRATA_Q36_NO_PREFETCH STRATA_Q36_SWIGLU_SKIM

echo >> "$OUT"
echo "########## 4gbVramStrata: 4 GB карта -Our профиль VRAM-давления ##########" >> "$OUT"
show 4gbVramStrata STRATA_VMM_SETTLE STRATA_VMM_RELEASE_WITH_ADDRESSES STRATA_NO_SPILL \
     STRATA_KV_INT8 STRATA_KV_MMA STRATA_GDN_MMA STRATA_FREEZE_EXPERTS STRATA_KERNEL_VRAM_FREE \
     STRATA_FOURGBVRAM_STAGED_TILES STRATA_FOURGBVRAM_STREAM_STAGE STRATA_MMQ_TAB_PICK

echo >> "$OUT"
echo "########## CacheKV-kinoyu: дисковый KV/PLE-кэш (наш путь к 160k/200k) ##########" >> "$OUT"
show Strata-CacheKV-kinoyu STRATA_DISK_CACHE_ASYNC

echo >> "$OUT"
echo "########## Lamina: 0 новых ключей - смотрим, что в логе ##########" >> "$OUT"
git -C "$FR/Lamina" log -14 --format='%h %ad %s' --date=short >> "$OUT" 2>&1

echo >> "$OUT"
echo "########## StrataPool: только своих 7 файлов в engine/src/pool (мульти-GPU) ##########" >> "$OUT"
show StrataPool STRATA_ROUTE_RESIDENT_BUDGET STRATA_STAGE_RESIDENT STRATA_POOL_PIN_GIB

echo >> "$OUT"
echo "########## кто из форков уже слил 0.2.19, а кто стоит на старой базе ##########" >> "$OUT"
for f in XeStrata Strata-V100 Lamina Strata-CacheKV-kinoyu 4gbVramStrata StrataPool StrataGP; do
    printf '%-24s ' "$f" >> "$OUT"
    git -C "$FR/$f" log -1 --format='%h %ad' --date=short >> "$OUT" 2>&1
    grep -rho "0\.2\.[0-9][0-9]*" "$FR/$f/CHANGELOG.md" "$FR/$f/engine/CHANGELOG.md" 2>/dev/null | sort -V | tail -1 | sed 's/^/    latest changelog: /' >> "$OUT"
done

cat "$OUT"
