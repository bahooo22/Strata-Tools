#!/bin/bash
# Приёмка документов после точки 160k: leakcheck по правленным файлам, затем пересборка витрины и --check.
set -u
LEAK="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
DOCS="C:/Projects/Strata-3060Ti/docs"
for f in \
  "$DOCS/measurements/grid-2026-11-08.md" \
  "$DOCS/measurements/grid-2026-11-08.en.md" \
  "C:/Projects/Strata-3060Ti/harness/reports/profiles.md"; do
  echo "--- leakcheck: $f"
  "$PY" "$LEAK" "$f"
  echo "rc=$?"
done
echo "--- build_manifest (пересборка)"
(cd "$DOCS" && "$PY" build_manifest.py)
echo "rc_build=$?"
echo "--- build_manifest --check"
(cd "$DOCS" && "$PY" build_manifest.py --check)
echo "rc_check=$?"
