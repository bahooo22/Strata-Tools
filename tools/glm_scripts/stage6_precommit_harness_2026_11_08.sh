#!/bin/bash
# Предкоммит-шаги ритуала для harness: индекс, numstat, сверка цифр тела, leakcheck тела.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
H="C:/Projects/Strata-3060Ti/harness"
CB="C:/Users/eXample/.qoder/skills/russian-commit-body-ritual/scripts/check_body.py"
LC="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"

cd "$H" || exit 1
git add -- reports/profiles.md
echo "===== git status --short (индекс) ====="
git status --short
echo
echo "===== numstat индекс против HEAD ====="
git diff --cached --numstat -- reports/profiles.md
echo
echo "===== check_body.py (до коммита) ====="
python -X utf8 "$CB" .git/MSG_profiles-mtp-attr -- reports/profiles.md
rc_cb=$?
echo "check_body rc=$rc_cb"
echo
echo "===== leakcheck по телу коммита (последний вызов) ====="
python -X utf8 "$LC" --prose .git/MSG_profiles-mtp-attr
rc_lc=$?
echo "leakcheck rc=$rc_lc"
