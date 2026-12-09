#!/bin/bash
# Полный вывод канонического leakcheck по витрине docs (manifest.js, data.js) и по архиву,
# из которого витрина наследует заголовки. Ничего не обрезается: нужны все строки-findings.
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
LEAK="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
for f in \
  "C:/Projects/Strata-3060Ti/docs/manifest.js" \
  "C:/Projects/Strata-3060Ti/docs/data.js" ; do
  echo "=== leakcheck $f"
  "$PY" -X utf8 "$LEAK" "$f"
  echo "rc=$?"
done
