#!/usr/bin/env bash
# Шаг 4 ритуала: коммит из файла тела + артефакт msg-<hash>.txt + самопроверка.
set -uo pipefail

H="C:/Projects/Strata-3060Ti/harness"
BODY="$H/.git/MSG_hauhaucs_grid"
ART="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session"

git -C "$H" commit -F "$BODY" || { echo "commit упал"; exit 1; }

HASH=$(git -C "$H" log -1 --format=%H)
SHORT=$(git -C "$H" log -1 --format=%h)
echo "hash=$HASH"

cp "$BODY" "$ART/msg-$SHORT.txt" && echo "артефакт: $ART/msg-$SHORT.txt"

echo "== подтверждение: заголовок, numstat, статус =="
git -C "$H" log -1 --format='%h %s'
git -C "$H" show --numstat --format='' HEAD | head -5
git -C "$H" status -sb

echo "== контроль: тело в логе совпадает с артефактом =="
git -C "$H" log -1 --format=%B > "$ART/committed-body-$SHORT.txt"
wc -l -c "$ART/msg-$SHORT.txt" "$ART/committed-body-$SHORT.txt"
