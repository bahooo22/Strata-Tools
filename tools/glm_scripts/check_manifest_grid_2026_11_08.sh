#!/bin/bash
# Добиваем два оставшихся пункта: заголовки раздела 5 в записях и код возврата --check.
DOC="C:/Projects/Strata-3060Ti/docs"
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"

echo "== заголовки раздела 5 в manifest.js =="
grep -o '5[.][^"]*window[^"]*' "$DOC/manifest.js" | head -4
grep -c 'pp collapses at' "$DOC/manifest.js"
grep -c 'обвал pp на Q4_K_M' "$DOC/manifest.js"

echo
echo "== --check =="
"$PY" -X utf8 "$DOC/build_manifest.py" --check > "E:/tmp/manifest_check_20261108.txt" 2>&1
rc=$?
echo "check rc=$rc"
head -4 "E:/tmp/manifest_check_20261108.txt"
