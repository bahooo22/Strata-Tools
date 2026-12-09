#!/usr/bin/env bash
# Шаг 5-8 ритуала: коммит тела, пост-скан, артефакт msg-<hash>.txt, уборка .git/MSG_*.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1

HARNESS='C:/Projects/Strata-3060Ti/harness'
BODY='.git/MSG_kitall-profiles'
LEAK='E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py'
STORE='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session'

cd "$HARNESS" || { echo "NO HARNESS DIR"; exit 9; }

echo "=== staged before commit ==="
git diff --cached --name-only
echo
git commit -F "$BODY"
rc_commit=$?
echo "rc_commit=$rc_commit"
[ "$rc_commit" -ne 0 ] && exit 1

SHORT=$(git rev-parse --short HEAD)
echo "=== tip ==="
git log -1 --format="%h %p %s"

echo
echo "=== post-commit numstat ==="
git show --numstat --format= HEAD

echo
echo "=== leakcheck on the committed body ==="
git log -1 --format=%B > /tmp/kitall_body.txt
python -X utf8 "$LEAK" --prose /tmp/kitall_body.txt 2>&1
rc_leak=$?
echo "rc_leak_post=$rc_leak"

echo
echo "=== artifact ==="
cp "$BODY" "$STORE/msg-$SHORT.txt"
ls -l "$STORE/msg-$SHORT.txt"

echo
echo "=== cleanup ==="
rm -f "$BODY" /tmp/kitall_body.txt
ls .git/MSG_* 2>/dev/null | wc -l
echo "=== status ==="
git status --short
echo "DONE sha=$SHORT"
