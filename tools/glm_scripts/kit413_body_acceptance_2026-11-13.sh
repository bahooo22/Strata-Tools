#!/usr/bin/env bash
# Приёмка тела только что сделанного коммита: скан, артефакт RU+EN в хранилище, уборка .git/MSG_*.
set -u
ENGINE="C:/Projects/Strata-3060Ti/engine"
STORE="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-13_session"
LEAK="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
BODY="$ENGINE/.git/MSG_kitdoc_links_2026-11-13"

cd "$ENGINE" || { echo "НЕ ЧИТАЛИ: нет дерева $ENGINE"; exit 2; }
SHORT=$(git rev-parse --short HEAD)
git log -1 --format=%B >/tmp/kit413_body.txt
echo "=== скан тела коммита $SHORT: байт=$(wc -c </tmp/kit413_body.txt) ==="
PYTHONIOENCODING=utf-8 PYTHONUTF8=1 python -X utf8 "$LEAK" --prose /tmp/kit413_body.txt
rc=$?
echo "rc(leakcheck body $SHORT)=$rc"

echo
echo "=== сверка цифр тела с git show --numstat ==="
PYTHONIOENCODING=utf-8 PYTHONUTF8=1 python -X utf8 "C:/Users/eXample/.qoder/skills/russian-commit-body-ritual/scripts/check_body.py" /tmp/kit413_body.txt --head
echo "rc(check_body --head)=$?"

mkdir -p "$STORE" || { echo "НЕ СОЗДАН каталог $STORE"; exit 2; }
cp "$BODY" "$STORE/msg-$SHORT.txt" && echo "артефакт: $STORE/msg-$SHORT.txt байт=$(wc -c <"$STORE/msg-$SHORT.txt")"

n_before=$(ls "$ENGINE"/.git/MSG_* 2>/dev/null | wc -l)
rm -f "$BODY"
echo "MSG_* до уборки: $n_before, после: $(ls "$ENGINE"/.git/MSG_* 2>/dev/null | wc -l)"
echo "=== git status --porcelain ==="
git status --porcelain
