#!/bin/bash
# Приёмка документов 08.11: leakcheck (канон, без справочного оборота «число+слово»)
# + пересборка data.js и повторная проверка манифеста.
# Каждый вызов печатает свой rc отдельно — составной код не читается.
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
LEAK="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
DOCS="C:/Projects/Strata-3060Ti/docs"

for f in \
  "$DOCS/measurements/grid-2026-11-08.md" \
  "$DOCS/measurements/grid-2026-11-08.en.md" \
  "$DOCS/measurements/README.md" \
  "$DOCS/measurements/README.en.md" ; do
  echo "=== leak $f"
  "$PY" -X utf8 "$LEAK" "$f"
  echo "rc=$?"
done

echo "=== build_manifest (rebuild)"
"$PY" -X utf8 "$DOCS/build_manifest.py"
echo "rc=$?"

echo "=== build_manifest --check"
"$PY" -X utf8 "$DOCS/build_manifest.py" --check
echo "rc=$?"
