#!/bin/bash
# Приёмка коммита ритуала #348: сверка цифр по готовому коммиту, скан ушедшего тела,
# артефакт msg-<hash>.txt в каталоге сессии, удаление своего файла тела из .git.
# Вызов: bash kit348_accept_commit_2026-11-12.sh <РЕПО> <slug файла тела>
set -u
REPO=$1
SLUG=$2
# В git-worktree файл .git — это указатель, поэтому каталог тела берём из git rev-parse --git-dir
# и приводим его к posix-виду: в worktree git печатает абсолютный Windows-путь с drive-буквой.
GITDIR=$(cygpath -u "$(git -C "$REPO" rev-parse --git-dir)")
case "$GITDIR" in
  /*) BODY=$GITDIR/MSG_$SLUG ;;
  *)  BODY=$REPO/$GITDIR/MSG_$SLUG ;;
esac
[ -f "$BODY" ] || { echo "ФАЙЛ ТЕЛА НЕ НАЙДЕН: $BODY"; exit 2; }
SESS="/e/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-12_session"
CHECKER="/e/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/check_body_numstat.py"
LEAK="/e/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
SHORT=$(git -C "$REPO" rev-parse --short HEAD)

echo "== коммит =="
git -C "$REPO" log -1 --format='%h %s'
echo "== numstat коммита =="
git -C "$REPO" show --numstat --format= HEAD
echo "== размер файла тела =="
wc -c < "$BODY" | tr -d '\n'; echo " байт"
wc -l < "$BODY" | tr -d '\n'; echo " строк"

echo "== сверка тела с numstat коммита =="
PYTHONIOENCODING=utf-8 PYTHONUTF8=1 python -X utf8 "$CHECKER" "$REPO" "$BODY" HEAD
echo "rc_check=$?"

echo "== артефакт msg-$SHORT.txt =="
git -C "$REPO" log -1 --format=%B > "$SESS/msg-$SHORT.txt"
wc -c < "$SESS/msg-$SHORT.txt" | tr -d '\n'; echo " байт"
PYTHONIOENCODING=utf-8 PYTHONUTF8=1 python -X utf8 "$LEAK" --prose "$SESS/msg-$SHORT.txt"
echo "rc_leak_artifact=$?"

echo "== уборка своего файла тела =="
rm -f "$BODY"
if [ -e "$BODY" ]; then echo "ОСТАЛСЯ: $BODY"; else echo "файл тела удалён"; fi
echo "== состояние дерева (своих правок быть не должно) =="
git -C "$REPO" status --porcelain
