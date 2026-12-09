#!/bin/bash
# Шаг 4-8 ритуала: leakcheck последним перед коммитом, коммит, приёмка тела,
# артефакт msg-<hash>.txt, уборка .git/MSG_*, финальный статус.
set -u
PY=/c/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe
LK=/e/eXample/Documents/Source/Github/leakcheck/leakcheck.py
CK="/c/Users/eXample/.qoder/skills/russian-commit-body-ritual/scripts/check_body.py"
ART=/e/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session
cd /c/Projects/Strata-3060Ti/harness || exit 1
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1

echo "== leakcheck тела (последний вызов перед коммитом) =="
"$PY" -X utf8 "$LK" --prose .git/MSG_profiles-cdh-0811
rc_leak=$?
echo "rc_leak=$rc_leak"
if [ "$rc_leak" -ne 0 ]; then
  echo "КОММИТ НЕ СДЕЛАН: скан не зелёный"
  exit 1
fi

echo "== commit =="
git commit -F .git/MSG_profiles-cdh-0811
echo "rc_commit=$?"
git log -1 --format="%h %p %s"
SHORT=$(git rev-parse --short HEAD)
echo "short=$SHORT"

echo "== numstat коммита =="
git show --numstat --format= HEAD

echo "== приёмка: тело из истории =="
git log -1 --format=%B > /e/tmp/body_after_commit.txt
wc -l -c /e/tmp/body_after_commit.txt
"$PY" -X utf8 "$CK" /e/tmp/body_after_commit.txt --head HEAD
echo "rc_check_head=$?"
"$PY" -X utf8 "$LK" --prose /e/tmp/body_after_commit.txt
rc_leak_after=$?
echo "rc_leak_after=$rc_leak_after"

echo "== артефакт =="
cp .git/MSG_profiles-cdh-0811 "$ART/msg-$SHORT.txt"
echo "rc_cp=$?"
ls -l "$ART/msg-$SHORT.txt" | cut -c1-80

echo "== уборка =="
rm -f .git/MSG_profiles-cdh-0811
ls .git/MSG_* 2>/dev/null | wc -l
echo "== status --porcelain =="
git status --porcelain
echo "== HEAD =="
git log -1 --format="%h %s"
