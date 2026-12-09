#!/usr/bin/env bash
# Как именно вызывался упаковщик раньше и что он берёт из сборки llama. Только чтение.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
G='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session'
S='E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts'
P='C:/Projects/Strata-3060Ti/harness/scripts/pack_kit.ps1'

echo "=== сохранённые вызовы pack_kit (по логам и скриптам) ==="
grep -rn "pack_kit" "$S"/*.sh "$S"/*.ps1 "$S"/*.py "$G"/*.log "$G"/*.txt 2>/dev/null | grep -v "Binary" | head -12 | sed 's/^/  /' | cut -c1-220

echo
echo "=== Get-Manifest: какие файлы из сборки llama ==="
awk '/^function Get-Manifest/,/^}/' "$P" | head -60 | sed 's/^/  /'

echo
echo "=== гейты и финал pack_kit ==="
grep -n "Write-Host\|exit \|Chk \|Zip\|размер\|МиБ" "$P" | tail -40 | sed 's/^/  /' | cut -c1-190
