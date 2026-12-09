#!/usr/bin/env bash
# Приёмка находок форков: есть ли уже это у НАС (тогда брать нечего) или реально отсутствует.
# Мера по вызовам/определениям в нашем дереве, не по упоминаниям в docs.
set -u
OURS="/c/Projects/Strata-3060Ti/engine"
OUT="/e/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-23_session/fork-ideas-vs-ours-2026-11-23.txt"
: > "$OUT"

probe() {  # $1 = метка, $2.. = паттерны grep по исходникам (engine/src + engine/include, без чужих бэкендов)
    local label="$1"; shift
    local hits
    hits=$(cd "$OURS" && grep -rn -e "$1" ${2:+-e "$2"} ${3:+-e "$3"} \
            --include='*.cu' --include='*.cuh' --include='*.cpp' --include='*.hpp' \
            engine/src engine/include 2>/dev/null | grep -v -e inkling2 -e /sycl/ -e /metal/)
    local n=$(printf '%s' "$hits" | grep -c . )
    printf '%-42s у нас: %s\n' "$label" "$([ "$n" -eq 0 ] && echo "НЕТ" || echo "ЕСТЬ ($n строк)")" >> "$OUT"
    [ "$n" -gt 0 ] && printf '%s\n' "$hits" | head -3 | sed 's/^/      /' >> "$OUT"
}

probe "flash-attention для prompt (FATTN)"      "fattn" "flash_attention" "flash_attn"
probe "tensor-core decode attention (FDEC)"     "fdec"
probe "KV-ядро по числу ключей (KV_MMA/KV_REG)" "STRATA_KV_MMA" "kv_mma" "register-blocked"
probe "VMM: cuMemCreate/cuMemMap"               "cuMemCreate" "cuMemMap" "CU_MEM_ALLOCATION"
probe "host-расположение для KV (VMM fallback)" "CU_MEM_LOCATION_TYPE_HOST"
probe "диалоговый кэш с tier-порядком"          "tier_order" "tier-order" "conversation_cache_tier"
probe "admit по свободной RAM"                  "conversation_memory_admit" "memory_admit"
probe "PLE на диске"                            "ple_disk_cache" "PLE_DISK"
probe "замороженные эксперты (детерминизм)"     "FREEZE_EXPERTS" "freeze_experts"
probe "MMQ таблица параметров как аргументы"    "MMQ_TAB_PICK" "moe_mmq_tab"
probe "бюджет кольца в байтах, слоты из пака"   "ring_budget_slots" "ring_bytes"
probe "pin-room Windows (RAM/2 - 2 GiB)"        "pin_room" "POOL_PIN_GIB"
probe "NVML-коррекция free VRAM"                "nvmlDeviceGetMemoryInfo" "nvml.h"
probe "статистика пути по токену (Q36_STATS)"   "q36_stats" "Q36_STATS"
probe "ребаланс каждые N позиций"               "rebalance_every" "REBALANCE_EVERY"
probe "потолок замен после промпта"             "prompt_swaps" "PROMPT_SWAPS"
probe "парковка session поверх slots (Lamina)"  "parked" "kBorrowParked" "park_budget"
probe "route resident budget (замена в рангах)" "ROUTE_RESIDENT_BUDGET" "resident_budget"

echo >> "$OUT"
echo "== наш собственный путь attention на prompt: что стоит вместо cuBLAS/FA ==" >> "$OUT"
grep -rn -e "cublas" -e "q36_fa_launch" "$OURS/engine/src/qwen35/q36_engine.cu" 2>/dev/null | head -6 >> "$OUT"

echo >> "$OUT"
echo "== сколько строк engine/src(без чужих бэкендов) в каждом форке vs у нас ==" >> "$OUT"
printf 'наше: %s\n' "$(cd "$OURS" && find engine/src -type f \( -name '*.cu' -o -name '*.cpp' -o -name '*.cuh' -o -name '*.hpp' \) | grep -vc -e inkling2 -e /sycl/ -e /metal/)" >> "$OUT"

cat "$OUT"
