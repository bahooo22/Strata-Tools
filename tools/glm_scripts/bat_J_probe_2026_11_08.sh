#!/bin/bash
# Содержимое трёх untracked bat этапа J (почему не приняты).
set -u
cd /c/Projects/Strata-3060Ti/harness/scripts || exit 1
for f in run_llama_heretic-q4km_110k.bat run_llama_heretic-q4km_122k.bat run_llama_heretic-q4km_128k-no_fa.bat; do
  echo "===== $f ====="
  grep -n -E "CTX|CHARS|set |порог|заказчик|1000" "$f" | cut -c1-140
done
echo "== CTX/CHARS в эталонном bat == "
grep -n -E "^set (CTX|CHARS)" run_llama_heretic-q4km_96k.bat 2>/dev/null | cut -c1-120
ls run_llama_heretic-q4km_*.bat
