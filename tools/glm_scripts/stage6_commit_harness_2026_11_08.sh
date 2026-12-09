#!/bin/bash
# Коммит этапа 6 в harness + посткоммитная приёмка, артефакт и уборка.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
H="C:/Projects/Strata-3060Ti/harness"
CB="C:/Users/eXample/.qoder/skills/russian-commit-body-ritual/scripts/check_body.py"
LC="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
SESS="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session"

cd "$H" || exit 1
git commit -F .git/MSG_profiles-mtp-attr
rc_commit=$?
echo "commit rc=$rc_commit"
git log -1 --format="%h %p %s"

echo
echo "===== numstat после коммита + сверка тела с --head ====="
git show --numstat --format= HEAD
python -X utf8 "$CB" .git/MSG_profiles-mtp-attr --head
rc_cb=$?
echo "check_body --head rc=$rc_cb"

echo
echo "===== leakcheck по телу уже сделанного коммита ====="
git log -1 --format=%B > /tmp/body_profiles_mtp.txt
python -X utf8 "$LC" --prose /tmp/body_profiles_mtp.txt
rc_lc=$?
echo "leakcheck(body) rc=$rc_lc"

echo
echo "===== артефакт msg-<hash>.txt ====="
SHORT=$(git rev-parse --short HEAD)
cp .git/MSG_profiles-mtp-attr "$SESS/msg-$SHORT.txt"
ls -l "$SESS/msg-$SHORT.txt"

echo
echo "===== уборка MSG и финальный статус ====="
rm -f .git/MSG_profiles-mtp-attr /tmp/body_profiles_mtp.txt
ls .git/MSG_* 2>/dev/null | wc -l
git status --short
