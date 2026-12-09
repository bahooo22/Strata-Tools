#!/bin/bash
# Приёмка правки утечек в inbox_autopilot.py: самопроверка не сломалась, сайдеккар не изменился,
# мерка по собственным файлам чиста.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
DOCS=/c/Projects/Strata-3060Ti/docs
SESS='/e/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session'
LEAK='/e/eXample/Documents/Source/Github/leakcheck/leakcheck.py'

echo '=== 1. py_compile ==='
python -m py_compile "$DOCS/inbox_autopilot.py"
rc_comp=$?
echo "rc(py_compile)=$rc_comp"

echo
echo '=== 2. саботаж-контроль автоматики ==='
python "$DOCS/inbox_autopilot.py" --selftest 2>&1 | tail -n 12
echo "rc(selftest)=${PIPESTATUS[0]}"
python "$DOCS/inbox_autopilot.py" --selftest > "$SESS/selftest-after-leakfix-2026-11-11.log" 2>&1
rc_self=$?
echo "rc(selftest, полный лог)=$rc_self"
grep -c '^PASS' "$SESS/selftest-after-leakfix-2026-11-11.log" | sed 's/^/PASS-строк: /'
grep -c '^FAIL' "$SESS/selftest-after-leakfix-2026-11-11.log" | sed 's/^/FAIL-строк: /'

echo
echo '=== 3. сайдеккар не сдвинулся от правки ==='
if cmp -s "$SESS/inbox-index-h1.js" "$DOCS/inbox-index.js"; then
  echo "САЙДЕККАР IDENTIC"; rc_side=0
else
  echo "САЙДЕККАР РАЗОШЁЛСЯ — нужен --parse"; rc_side=1
fi

echo
echo '=== 4. leakcheck по файлам этой работы ==='
cd /c/Projects/Strata-3060Ti || exit 9
python -X utf8 "$LEAK" --prose docs/inbox_autopilot.py docs/app.js docs/style.css \
  docs/index.html docs/manifest.js docs/build_manifest.py docs/inbox-index.js
rc_leak=$?
echo "rc(leakcheck)=$rc_leak"

echo
echo "ИТОГ: comp=$rc_comp selftest=$rc_self sidecar=$rc_side leak=$rc_leak"
