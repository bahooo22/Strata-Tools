#!/bin/bash
# Приёмка этапа 6 после правок атрибуции MTP/att: состояние git-дерева harness,
# пересборка витрины docs и проверка --check, плюс печать адресов правок.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1

echo "===== 1. harness: git status/branch/tip ====="
git -C "C:/Projects/Strata-3060Ti/harness" status --short
echo "--- tip"
git -C "C:/Projects/Strata-3060Ti/harness" log -1 --format="%h %s"

echo
echo "===== 2. profiles.md: исправленные места (контекст) ====="
grep -n "MTP 0" "C:/Projects/Strata-3060Ti/harness/reports/profiles.md"

echo
echo "===== 3. пересборка витрины docs ====="
python "C:/Projects/Strata-3060Ti/docs/build_manifest.py"
rc_build=$?
echo "build_manifest rc=$rc_build"

echo
echo "===== 4. гейт витрины --check ====="
python "C:/Projects/Strata-3060Ti/docs/build_manifest.py" --check
rc_check=$?
echo "build_manifest --check rc=$rc_check"

echo
echo "===== 5. изменённые файлы docs (mtime сегодня) ====="
find "C:/Projects/Strata-3060Ti/docs" -name "*.md" -newermt "2026-11-08 00:00" -printf "%TY-%Tm-%Td %TH:%TM %p\n" | sort
