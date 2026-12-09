#!/bin/bash
# Leakcheck по тронутым документам (включая harness/reports/profiles.md) + витрина + --check.
DOC="C:/Projects/Strata-3060Ti/docs"
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
LK="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"

echo "== leakcheck --prose =="
"$PY" -X utf8 "$LK" --prose \
  "$DOC/measurements/grid-2026-11-08.md" \
  "$DOC/measurements/grid-2026-11-08.en.md" \
  "C:/Projects/Strata-3060Ti/harness/reports/profiles.md"
echo "leakcheck rc=$?"

echo
echo "== пересборка витрины =="
"$PY" -X utf8 "$DOC/build_manifest.py" 2>&1 | tail -2

echo
echo "== --check =="
"$PY" -X utf8 "$DOC/build_manifest.py" --check > "E:/tmp/manifest_check3_20261108.txt" 2>&1
echo "check rc=$?"
tail -3 "E:/tmp/manifest_check3_20261108.txt"

echo
echo "== размеры и строки трёх файлов =="
wc -lc "$DOC/measurements/grid-2026-11-08.md" "$DOC/measurements/grid-2026-11-08.en.md" \
  "C:/Projects/Strata-3060Ti/harness/reports/profiles.md"
