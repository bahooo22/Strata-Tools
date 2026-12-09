#!/bin/bash
# Диагноз падения этапа E: переводы строк в бате, наличие gate_ram.ps1 и стоковой сборки.
set -u
H=/c/Projects/Strata-3060Ti/harness/scripts
for f in "$H/run-stock-llama-gpu.bat" "$H/run-fork-llama-stockflags.bat"; do
  printf '%s: ' "$(basename "$f")"
  cr=$(tr -dc '\r' < "$f" | wc -c)
  lf=$(tr -dc '\n' < "$f" | wc -c)
  printf 'CR=%s LF=%s размер=%s\n' "$cr" "$lf" "$(stat -c %s "$f")"
done

echo "--- gate_ram.ps1:"
ls -l "$H/gate_ram.ps1" 2>&1
echo "--- стоковая сборка llama:"
ls -l /c/Projects/Strata-3060Ti/llama-3cf/build-stock/bin/llama-server.exe 2>&1
echo "--- форковая сборка llama:"
ls -l /c/Projects/Strata-3060Ti/llama-master/build-master/bin/llama-server.exe 2>&1

echo "--- строки 49-56 run-stock-llama-gpu.bat как байты (первые 200):"
sed -n '49,56p' "$H/run-stock-llama-gpu.bat" | od -c | head -n 12
