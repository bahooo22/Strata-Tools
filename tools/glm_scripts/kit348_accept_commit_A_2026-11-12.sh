#!/bin/bash
# Приёмка коммита A (#348, метка холодности): сверка цифр по коммиту, скан ушедшего тела,
# артефакт msg-<hash>.txt в каталоге сессии, удаление своего файла тела из .git.
# Вызов: bash kit348_accept_commit_A_2026-11-12.sh
set -u
REPO=/c/Projects/Strata-3060Ti/engine
BODY=$REPO/.git/MSG_348coldness-main-20261112
SESS="/e/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-12_session"
CHECKER="/e/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/check_body_numstat.py"
LEAK="/e/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
SHORT=$(git -C "$REPO" rev-parse --short HEAD)

echo "== коммит =="
git -C "$REPO" log -1 --format='%h %s'
echo "== numstat коммита =="
git -C "$REPO" show --numstat --format= HEAD

echo "== сверка тела с numstat коммита =="
PYTHONIOENCODING=utf-8 PYTHONUTF8=1 python -X utf8 "$CHECKER" "$REPO" "$BODY" HEAD
echo "rc_check=$?"

echo "== артефакт msg-$SHORT.txt =="
git -C "$REPO" log -1 --format=%B > "$SESS/msg-$SHORT.txt"
wc -c < "$SESS/msg-$SHORT.txt" | tr -d '\n'
echo " байт"
PYTHONIOENCODING=utf-8 PYTHONUTF8=1 python -X utf8 "$LEAK" --prose "$SESS/msg-$SHORT.txt"
echo "rc_leak_artifact=$?"

echo "== тело из истории (тот же скан по git log) =="
git -C "$REPO" log -1 --format=%B > /c/tmp/bodyA_$SHORT.txt
PYTHONIOENCODING=utf-8 PYTHONUTF8=1 python -X utf8 "$LEAK" --prose /c/tmp/bodyA_$SHORT.txt
echo "rc_leak_history=$?"

echo "== уборка своего файла тела =="
rm -f "$BODY" /c/tmp/bodyA_$SHORT.txt /e/tmp/MSG_348sabotage /e/tmp/msg348_sabotage_check.py
ls "$REPO/.git"/MSG_* 2>/dev/null | wc -l
echo "== состояние дерева =="
git -C "$REPO" status --porcelain
