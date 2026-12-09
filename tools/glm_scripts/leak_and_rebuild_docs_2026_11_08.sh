#!/bin/bash
# Leakcheck по тронутым документам + пересборка витрины + гейт --check.
DOC="C:/Projects/Strata-3060Ti/docs"
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
LK="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"

echo "== интерфейс leakcheck =="
"$PY" -X utf8 "$LK" --help 2>&1 | head -20

echo
echo "== leakcheck: сетка RU/EN + индексы + отчёт помощницы =="
"$PY" -X utf8 "$LK" --prose \
  "$DOC/measurements/grid-2026-11-08.md" \
  "$DOC/measurements/grid-2026-11-08.en.md" \
  "$DOC/measurements/README.md" \
  "$DOC/measurements/README.en.md" \
  "$DOC/reports/2026-11-08-stock-vs-fork.md" \
  "$DOC/reports/2026-11-08-stock-vs-fork.ru.md"
echo "leakcheck rc=$?"

echo
echo "== пересборка витрины (README правились) =="
"$PY" -X utf8 "$DOC/build_manifest.py" 2>&1 | head -3

echo
echo "== --check =="
"$PY" -X utf8 "$DOC/build_manifest.py" --check > "E:/tmp/manifest_check2_20261108.txt" 2>&1
rc=$?
echo "check rc=$rc"
head -3 "E:/tmp/manifest_check2_20261108.txt"
