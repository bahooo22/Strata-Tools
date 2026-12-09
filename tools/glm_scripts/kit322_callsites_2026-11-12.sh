#!/bin/bash
# Печатает места вызова CI-скриптов в трёх workflow вместе с флагами ближайшего оператора
# присваивания/вызова: сверка «флаг существует где-то» не ловит перепутанный носитель.
# Вызов: kit322_callsites_2026-11-12.sh
set -u
ENG=/c/Projects/Strata-3060Ti/engine
LK=/c/Projects/Strata-3060Ti/llama-kit
for w in "$ENG/.github/workflows/kit-build.yml" "$ENG/.github/workflows/kit-release.yml" \
         "$LK/.github/workflows/kit-build-cuda.yml"; do
    [ -s "$w" ] || { echo "ОТКАЗ: нет или пуст $w"; exit 2; }
    echo "======== $(basename "$w") ========"
    tr -d '\r' < "$w" | grep -v '^[[:space:]]*#' \
        | grep -nE 'build_kit\.ps1|pack_kit\.ps1|install_cuda_redist\.ps1|patch_markers\.py|kit_dll_deps\.py|verify_zip\.sh|^\s*\$a\s*\+?=\s*@\(|^\s*[A-Za-z_]+\s+[-@]' \
        | sed 's/^/  /'
done
