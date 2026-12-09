#!/bin/bash
# Гейт витрины после ручной правки manifest.js: пересборка, --check, leakcheck по тронутым файлам.
DOC="C:/Projects/Strata-3060Ti/docs"
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
LK="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"

echo "== manifest.js: ручные строки на диске =="
grep -n 'measurements/README.md' "$DOC/manifest.js" | head -5
grep -n 'harness/reports/profiles.md' "$DOC/manifest.js" | head -5
echo "rc=$?"

echo
echo "== фактические размеры с диска =="
wc -l -c "$DOC/measurements/README.md" "$DOC/harness/reports/profiles.md" 2>/dev/null
wc -l -c "C:/Projects/Strata-3060Ti/harness/reports/profiles.md"

echo
echo "== пересборка витрины =="
"$PY" -X utf8 "$DOC/build_manifest.py" 2>&1 | head -5
echo "build rc=${PIPESTATUS[0]}"

echo
echo "== --check =="
"$PY" -X utf8 "$DOC/build_manifest.py" --check > "E:/tmp/manifest_check3_20261108.txt" 2>&1
echo "check rc=$?"
cat "E:/tmp/manifest_check3_20261108.txt"

echo
echo "== leakcheck: документы + manifest.js =="
"$PY" -X utf8 "$LK" --prose \
  "$DOC/measurements/grid-2026-11-08.md" \
  "$DOC/measurements/grid-2026-11-08.en.md" \
  "$DOC/manifest.js" \
  "C:/Projects/Strata-3060Ti/harness/reports/profiles.md"
echo "leakcheck rc=$?"
