#!/bin/bash
# Пересборка витрины после правки двух нарезок + повторный гейт CJK по области автоматики.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
DOCS=/c/Projects/Strata-3060Ti/docs
cd /c/Projects/Strata-3060Ti || exit 9

echo '=== 1. пересборка data.js ==='
python "$DOCS/build_manifest.py"
rc_build=$?
echo "rc(build)=$rc_build"
ls -la "$DOCS/data.js"

echo
echo '=== 2. --check и --check-budget ==='
python "$DOCS/build_manifest.py" --check
rc_check=$?
echo "rc(check)=$rc_check"
python "$DOCS/build_manifest.py" --check-budget
rc_budget=$?
echo "rc(check-budget)=$rc_budget"

echo
echo '=== 3. гейт CJK по области автоматики ==='
bash "E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/inbox_leak_gate_2026-11-11.sh" \
  > "E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session/leak-gate-2026-11-11.log" 2>&1
rc_gate=$?
tail -n 22 "E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session/leak-gate-2026-11-11.log"

echo
echo "ИТОГ: build=$rc_build check=$rc_check budget=$rc_budget gate-log-rc=$rc_gate"
