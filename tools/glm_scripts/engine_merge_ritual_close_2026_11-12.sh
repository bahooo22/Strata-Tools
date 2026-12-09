#!/usr/bin/env bash
# Закрытие ритуала мерж-коммита engine: приёмка тела из истории, артефакт msg-<hash>.txt, уборка .git/MSG_*.
set -u
E="/c/Projects/Strata-3060Ti/engine"
OUT="/e/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-12_session"
LEAK="/e/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1 LC_ALL=C.UTF-8

short="$(git -C "$E" rev-parse --short HEAD)"
echo "=== HEAD ==="
git -C "$E" log -1 --format='%h %p %s'
echo "short=$short"

echo
echo "=== numstat мерж-коммита (должно быть пусто: -s ours) ==="
git -C "$E" show --numstat --format= HEAD | head -5
echo "строк numstat: $(git -C "$E" show --numstat --format= HEAD | wc -l)"

echo
echo "=== приёмка тела из истории ==="
git -C "$E" log -1 --format=%B > /tmp/body_$short.txt
wc -c < /tmp/body_$short.txt
python "$LEAK" --prose /tmp/body_$short.txt; rc=$?
echo "leakcheck тела rc=$rc"

echo
echo "=== артефакт msg-<hash>.txt ==="
cp /tmp/body_$short.txt "$OUT/msg-$short.txt"
ls -l "$OUT/msg-$short.txt"
python "$LEAK" --prose "$OUT/msg-$short.txt"; rc2=$?
echo "leakcheck артефакта rc=$rc2"

echo
echo "=== уборка .git/MSG_* ==="
ls "$E/.git/"MSG_* 2>/dev/null
rm -f "$E/.git/MSG_prepush-main-sync-2026-11-12"
echo "осталось файлов MSG_*: $(ls "$E/.git/"MSG_* 2>/dev/null | wc -l)"

echo
echo "=== итоговое состояние рабочего дерева engine ==="
git -C "$E" status --porcelain | head -10
echo "записей: $(git -C "$E" status --porcelain | wc -l)"

echo
echo "=== сверка local main против origin/main ==="
git -C "$E" rev-parse --short=9 HEAD origin/main
git -C "$E" rev-list --left-right --count main...origin/main
