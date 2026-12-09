#!/bin/bash
# Находим ручные записи в manifest.js, которые разошлись с диском, и печатаем фактические размеры.
DOC="C:/Projects/Strata-3060Ti/docs"
echo "== записи в manifest.js по разошедшимся путям =="
grep -n -e 'profiles.md' -e 'measurements/README' "$DOC/manifest.js"

echo
echo "== фактические размеры =="
wc -lc "$DOC/measurements/README.md" "$DOC/measurements/README.en.md" \
  "C:/Projects/Strata-3060Ti/harness/reports/profiles.md"

echo
echo "== что говорит --check целиком =="
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
"$PY" -X utf8 "$DOC/build_manifest.py" --check 2>&1 | grep -n 'замечание' | head -20
