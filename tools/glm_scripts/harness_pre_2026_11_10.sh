#!/usr/bin/env bash
# Пред-гейт ритуала коммита harness (10.11): add по именам -> numstat индекса -> сверка тела -> leakcheck.
# Ничего не коммитит. Вызов: harness_pre_2026_11_10.sh MSG_SLUG FILE [FILE...]
set -uo pipefail

H="C:/Projects/Strata-3060Ti/harness"
LEAK="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
CHECK="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/check_body_numstat.py"

SLUG="$1"; shift
BODY="$H/.git/MSG_$SLUG"

if [ ! -r "$BODY" ]; then
  echo "тело не читается: $BODY"
  exit 2
fi

echo "== 1. git add по именам =="
git -C "$H" add -- "$@" || { echo "add упал"; exit 1; }
echo "-- staged numstat --"
git -C "$H" diff --cached HEAD --numstat
echo "-- статус (чужого в индексе быть не должно) --"
git -C "$H" status -sb

echo
echo "== 2. сверка тела с индексом =="
python -X utf8 "$CHECK" "$H" "$BODY"; echo "check_body rc=$?"

echo
echo "== 3. leakcheck тела (последняя мера перед коммитом) =="
python -X utf8 "$LEAK" --prose "$BODY"; echo "leakcheck rc=$?"
wc -l -c "$BODY"
