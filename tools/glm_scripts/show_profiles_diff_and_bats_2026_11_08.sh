#!/bin/bash
# Дословный diff profiles.md + содержимое трёх bat помощницы (проверка перед коммитом).
H="C:/Projects/Strata-3060Ti/harness"
cd "$H" || exit 1
echo "===== diff reports/profiles.md ====="
git diff -- reports/profiles.md | cat
echo
echo "===== run_llama_heretic-q4km_110k.bat ====="
cat scripts/run_llama_heretic-q4km_110k.bat
echo "rc=$?"
echo
echo "===== run_llama_heretic-q4km_122k.bat ====="
cat scripts/run_llama_heretic-q4km_122k.bat
echo "rc=$?"
echo
echo "===== run_llama_heretic-q4km_128k-no_fa.bat ====="
cat scripts/run_llama_heretic-q4km_128k-no_fa.bat
echo "rc=$?"
