#!/usr/bin/env bash
# Подшаг (b)+(a)-контроль: разбор docs/inbox, сайдеккар, байтовая полнота, гейты витрины
# и положительный контроль SKIP_DIRS (без вырезки сырьё уехало бы в data.js).
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
ROOT=/c/Projects/Strata-3060Ti
DOCS=$ROOT/docs
SESS='/e/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session'
GLM='/e/eXample/Documents/Source/Github/_work_with_llm/glm/scripts'

echo '=== 1. разбор docs/inbox: полнота, счётчики, сайдеккар в inbox-index.js ==='
start=$(date +%s%N)
python "$DOCS/parse_inbox.py" "$DOCS/inbox" --fullness --stats --js "$DOCS/inbox-index.js"
rc_parse=$?
end=$(date +%s%N)
echo "rc(parse)=$rc_parse  мс=$(( (end - start) / 1000000 ))"

echo
echo '=== 2. второй прогон сайдеккара: детерминизм по байтам ==='
python "$DOCS/parse_inbox.py" "$DOCS/inbox" --js "$SESS/inbox-index-second.js" > /dev/null 2>&1
echo "rc(progon2)=$?"
if cmp -s "$DOCS/inbox-index.js" "$SESS/inbox-index-second.js"; then
  echo "ДЕТЕРМИНИЗМ OK: файлы побайтово совпали"
  rc_det=0
else
  echo "ДЕТЕРМИНИЗМ FAIL: прогоны разошлись"
  rc_det=1
fi
ls -la "$DOCS/inbox-index.js"

echo
echo '=== 3. гейт витрины: --check (число записей не выросло из-за inbox) ==='
python "$DOCS/build_manifest.py" --check
rc_check=$?
echo "rc(check)=$rc_check"

echo
echo '=== 4. --check-budget ==='
python "$DOCS/build_manifest.py" --check-budget
rc_budget=$?
echo "rc(check-budget)=$rc_budget"

echo
echo '=== 5. положительный контроль SKIP_DIRS ==='
python "$GLM/inbox_skip_dirs_control_2026-11-11.py"
rc_ctl=$?
echo "rc(skip-dirs-control)=$rc_ctl"

echo
echo "ИТОГ: parse=$rc_parse det=$rc_det check=$rc_check budget=$rc_budget control=$rc_ctl"
