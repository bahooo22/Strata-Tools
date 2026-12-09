#!/bin/bash
# Финальная мерка шага: leakcheck трёх документов, пересборка витрины, --check, numstat profiles.md.
DOC="C:/Projects/Strata-3060Ti/docs"
H="C:/Projects/Strata-3060Ti/harness"
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
LK="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"

echo "== leakcheck --prose (три документа шага) =="
"$PY" -X utf8 "$LK" --prose \
  "$DOC/measurements/grid-2026-11-08.md" \
  "$DOC/measurements/grid-2026-11-08.en.md" \
  "$H/reports/profiles.md" > "E:/tmp/leak_final_step_20261108.txt" 2>&1
echo "leakcheck rc=$?"
tail -3 "E:/tmp/leak_final_step_20261108.txt"

echo
echo "== пересборка витрины =="
"$PY" -X utf8 "$DOC/build_manifest.py" > "E:/tmp/build_final_step_20261108.txt" 2>&1
echo "build rc=$?"
tail -2 "E:/tmp/build_final_step_20261108.txt"

echo
echo "== --check =="
"$PY" -X utf8 "$DOC/build_manifest.py" --check > "E:/tmp/check_final_step_20261108.txt" 2>&1
echo "check rc=$?"
grep -c "manifest говорит" "E:/tmp/check_final_step_20261108.txt"
tail -2 "E:/tmp/check_final_step_20261108.txt"

echo
echo "== размеры и numstat =="
wc -lc "$DOC/measurements/grid-2026-11-08.md" "$DOC/measurements/grid-2026-11-08.en.md" "$H/reports/profiles.md"
git -C "$H" diff --numstat -- reports/profiles.md
