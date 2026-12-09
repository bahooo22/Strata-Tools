#!/usr/bin/env bash
# Коммит документации прогона 12 в engine. Порядок ритуала: цифры сверяются до add,
# скан утечек по телу - последний вызов перед git commit -F, после коммита перечитывается
# живое тело. пуша здесь нет - он отдельным решением.
set -u
E="C:/Projects/Strata-3060Ti/engine"
MSG="$E/.git/MSG_kit458_run12_docs"
LEAK="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
FILES=("README.md" "packaging/README.md" "packaging/kit/README.ru.md" "packaging/kit/README.en.md")

echo "=== 1. что в дереве (проверка на чужое) ==="
git -C "$E" status --short

echo
echo "=== 2. numstat до add (эталон для тела) ==="
git -C "$E" diff --numstat -- "${FILES[@]}" 2>/dev/null | grep -v '^warning'

echo
echo "=== 3. скан тела коммита (последний вызов перед коммитом) ==="
if [ ! -f "$MSG" ]; then echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет тела $MSG"; exit 2; fi
echo "вход: $MSG байт=$(wc -c <"$MSG") строк=$(wc -l <"$MSG")"
PYTHONIOENCODING=utf-8 PYTHONUTF8=1 python -X utf8 "$LEAK" --prose "$MSG"
rc_leak=$?
echo "rc(leakcheck тела)=$rc_leak"
case $rc_leak in
  0) ;;
  1) echo "ОСТАНОВЛЕНО: в теле находки - коммит не состоится"; exit 1 ;;
  *) echo "ОСТАНОВЛЕНО: проверка не состоялась (rc=$rc_leak)"; exit 2 ;;
esac

echo
echo "=== 4. add по именам и индекс ==="
git -C "$E" add -- "${FILES[@]}" || { echo "ОСТАНОВЛЕНО: add не прошёл"; exit 2; }
git -C "$E" status --short

echo
echo "=== 5. коммит ==="
git -C "$E" commit -F "$MSG"
rc_commit=$?
echo "rc(commit)=$rc_commit"
[ "$rc_commit" -ne 0 ] && exit 1

echo
echo "=== 6. numstat снятого коммита ==="
git -C "$E" show --numstat --format="%h %s" HEAD | grep -v '^warning'

echo
echo "=== 7. перечитка живого тела тем же сканом ==="
git -C "$E" log -1 --format=%B >/tmp/kit458_body.txt
echo "вход: /tmp/kit458_body.txt байт=$(wc -c </tmp/kit458_body.txt)"
PYTHONIOENCODING=utf-8 PYTHONUTF8=1 python -X utf8 "$LEAK" --prose /tmp/kit458_body.txt
rc_after=$?
echo "rc(leakcheck после коммита)=$rc_after"

echo
echo "=== 8. осталось незакоммиченного ==="
git -C "$E" status --short
