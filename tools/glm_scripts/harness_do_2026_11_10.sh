#!/usr/bin/env bash
# Шаг коммита harness (10.11): commit -F -> numstat -> артефакт msg-<hash>.txt -> пост-скан тела -> уборка.
# Вызов: harness_do_2026_11_10.sh MSG_SLUG
set -uo pipefail

H="C:/Projects/Strata-3060Ti/harness"
LEAK="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
ART="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-10_session"

SLUG="$1"
BODY="$H/.git/MSG_$SLUG"
DUMP="$ART/committed-body-$SLUG.txt"

git -C "$H" commit -F "$BODY" || { echo "commit упал"; exit 1; }

SHORT=$(git -C "$H" log -1 --format=%h)
echo "== заголовок и numstat =="
git -C "$H" log -1 --format='%h %s'
git -C "$H" show --numstat --format='' HEAD
echo "== статус =="
git -C "$H" status -sb

cp "$BODY" "$ART/msg-$SHORT.txt" && echo "артефакт: $ART/msg-$SHORT.txt"

git -C "$H" log -1 --format=%B > "$DUMP"
echo "== пост-скан тела из истории =="
python -X utf8 "$LEAK" --prose "$DUMP"; echo "leakcheck rc=$?"
wc -l -c "$ART/msg-$SHORT.txt" "$DUMP"

rm -f "$BODY"
echo "== своих MSG_ осталось: $(ls "$H/.git/"MSG_* 2>/dev/null | wc -l) =="
