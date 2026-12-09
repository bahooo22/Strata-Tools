#!/usr/bin/env bash
# Шаг 2 + шаг 4 ритуала для коммита профилей kit-all в harness.
# Мерки: сверка (+N/-M) тела с индексом, затем скан утечек по телу.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1

HARNESS='C:/Projects/Strata-3060Ti/harness'
BODY='.git/MSG_kitall-profiles'
CHECK='C:/Users/eXample/.qoder/skills/russian-commit-body-ritual/scripts/check_body.py'
LEAK='E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py'

cd "$HARNESS" || { echo "NO HARNESS DIR"; exit 9; }

echo "=== file ==="
wc -l -c "$BODY"
echo
echo "=== index numstat ==="
git diff --cached --numstat
echo
echo "=== unstaged delta on the six paths (must be empty) ==="
git diff --numstat -- README.md README_en.md config/strata-kitall-96k-super.json \
  config/strata-kitall-96k-fa-super.json config/strata-kitall-128k-super.json \
  config/strata-kitall-128k-fa-super.json
echo "(empty above = index content = worktree content)"
echo

if [ ! -f "$CHECK" ]; then echo "NO check_body.py AT $CHECK"; exit 8; fi
echo "=== check_body (pre-commit, against index) ==="
python "$CHECK" "$BODY" -- README.md README_en.md config/strata-kitall-*.json 2>&1
rc_body=$?
echo "rc_check_body=$rc_body"
echo

if [ ! -f "$LEAK" ]; then echo "NO leakcheck AT $LEAK"; exit 7; fi
echo "=== leakcheck version ==="
python -X utf8 "$LEAK" --version 2>&1
echo
echo "=== leakcheck --prose on the body (LAST call before commit) ==="
python -X utf8 "$LEAK" --prose "$BODY" 2>&1
rc_leak=$?
echo "rc_leak=$rc_leak"
echo
echo "=== verdict ==="
echo "body_numstat_rc=$rc_body leakcheck_rc=$rc_leak"
