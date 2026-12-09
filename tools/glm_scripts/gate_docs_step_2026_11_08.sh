#!/bin/bash
# Гейт шага: leakcheck по трём документам + manifest.js, пересборка витрины, --check, размеры.
DOC="C:/Projects/Strata-3060Ti/docs"
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
LK="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"

echo "== leakcheck --prose (grid RU/EN, profiles.md, manifest.js) =="
"$PY" -X utf8 "$LK" --prose \
  "$DOC/measurements/grid-2026-11-08.md" \
  "$DOC/measurements/grid-2026-11-08.en.md" \
  "C:/Projects/Strata-3060Ti/harness/reports/profiles.md" \
  "$DOC/manifest.js"
echo "leakcheck rc=$?"

echo
echo "== пересборка витрины =="
"$PY" -X utf8 "$DOC/build_manifest.py" > "E:/tmp/manifest_build_20261108_step.txt" 2>&1
echo "build rc=$?"
tail -3 "E:/tmp/manifest_build_20261108_step.txt"

echo
echo "== --check =="
"$PY" -X utf8 "$DOC/build_manifest.py" --check > "E:/tmp/manifest_check_20261108_step.txt" 2>&1
echo "check rc=$?"
tail -5 "E:/tmp/manifest_check_20261108_step.txt"

echo
echo "== размеры на диске =="
wc -lc "$DOC/measurements/grid-2026-11-08.md" "$DOC/measurements/grid-2026-11-08.en.md" \
  "C:/Projects/Strata-3060Ti/harness/reports/profiles.md"
