#!/bin/bash
# Приёмка документов этапа 6 (08.11): отчёт «сток против форка» в двух зеркалах,
# индексы docs/ и measurements/, затем пересборка витрины и повторная проверка манифеста.
# Каждый вызов печатает свой rc отдельно — составной код не читается.
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
LEAK="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
DOCS="C:/Projects/Strata-3060Ti/docs"

for f in \
  "$DOCS/reports/2026-11-08-stock-vs-fork.md" \
  "$DOCS/reports/2026-11-08-stock-vs-fork.ru.md" \
  "$DOCS/README.md" \
  "$DOCS/README.en.md" \
  "$DOCS/measurements/grid-2026-11-08.md" \
  "$DOCS/measurements/grid-2026-11-08.en.md" \
  "$DOCS/measurements/README.md" \
  "$DOCS/measurements/README.en.md" \
  "$DOCS/manifest.js" ; do
  echo "=== leak $f"
  "$PY" -X utf8 "$LEAK" "$f"
  echo "rc=$?"
done

echo "=== anchors in report pair (мерка читает один файл за вызов, только поломки)"
for f in "$DOCS/reports/2026-11-08-stock-vs-fork.md" "$DOCS/reports/2026-11-08-stock-vs-fork.ru.md"; do
  "$PY" -X utf8 "E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/check_md_anchors.py" \
    "$f" --only-bad
  echo "rc=$?  (файл $f; учти: якоря на engine-stock/ и glm/ мерка resolving по имени файла, а не по дереву)"
done

echo "=== build_manifest (rebuild)"
"$PY" -X utf8 "$DOCS/build_manifest.py"
echo "rc=$?"

echo "=== build_manifest --check"
"$PY" -X utf8 "$DOCS/build_manifest.py" --check
echo "rc=$?"
