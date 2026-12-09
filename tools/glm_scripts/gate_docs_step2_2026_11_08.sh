#!/bin/bash
# Дочитываю гейт: замечания vitrine--check, чистота собранного data.js, размеры документов.
DOC="C:/Projects/Strata-3060Ti/docs"
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
LK="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"

echo "== замечания вида «manifest говорит» в --check =="
grep -c "manifest говорит" "E:/tmp/manifest_check_20261108_step.txt"
echo "grep rc=$?"

echo
echo "== leakcheck по собранному data.js =="
"$PY" -X utf8 "$LK" --prose "$DOC/data.js" > "E:/tmp/leak_datajs_20261108.txt" 2>&1
echo "data.js leakcheck rc=$?"
tail -4 "E:/tmp/leak_datajs_20261108.txt"

echo
echo "== размеры трёх документов =="
wc -lc "$DOC/measurements/grid-2026-11-08.md" "$DOC/measurements/grid-2026-11-08.en.md" \
  "C:/Projects/Strata-3060Ti/harness/reports/profiles.md"
