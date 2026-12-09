#!/usr/bin/env bash
# Ритуал коммита harness: add -> пересъёмка numstat -> сверка тела -> leakcheck -> commit -F -> артефакт.
set -uo pipefail

H="C:/Projects/Strata-3060Ti/harness"
BODY="$H/.git/MSG_hauhaucs_grid"
LEAK="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
CHECK="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/check_body_numstat.py"
ART="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session"

echo "== 1. git add =="
git -C "$H" add reports/profiles.md || { echo "add упал"; exit 1; }
echo "-- staged numstat --"
git -C "$H" diff --cached HEAD --numstat
echo "-- полный статус после add (ничего чужого не должно быть) --"
git -C "$H" status -sb

echo
echo "== 2. сверка тела с индексом =="
python "$CHECK" "$H" "$BODY"; echo "check_body rc=$?"

echo
echo "== 3. leakcheck тела (последняя мера перед коммитом) =="
python "$LEAK" --prose "$BODY"; echo "leakcheck rc=$?"
