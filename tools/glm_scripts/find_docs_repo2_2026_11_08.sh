#!/bin/bash
# Где версионируются витринные docs/: engine-репозиторий по имени файла и индекс манифеста.
E="C:/Projects/Strata-3060Ti/engine"
echo "== engine: есть ли docs в индексе =="
git -C "$E" ls-files 2>&1 | grep "^docs/" | head -10
echo "всего docs-записей: $(git -C "$E" ls-files 2>&1 | grep -c '^docs/')"
echo
echo "== engine: лог по grid-2026-11-08 =="
git -C "$E" log --oneline -3 -- "docs/measurements/grid-2026-11-08.md" 2>&1
echo
echo "== engine: tip и status =="
git -C "$E" log --oneline -3 2>&1
git -C "$E" status -sb 2>&1 | head -25
echo
echo "== где лежит docs/build_manifest.py и его git-статус =="
ls -la "C:/Projects/Strata-3060Ti/docs/build_manifest.py" 2>&1
echo
echo "== манифест: записи по трём файлам =="
grep -n -A6 -E "grid-2026-11-08|profiles\.md" "C:/Projects/Strata-3060Ti/docs/manifest.js" 2>&1 | head -60
