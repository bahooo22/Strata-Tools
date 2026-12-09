#!/usr/bin/env bash
# Приёмка тела коммита 83be5f2bb (клон llama.cpp): скан, цифры, артефакт RU+EN, уборка .git/MSG_*.
set -u
LL="C:/Projects/Strata-3060Ti/llama.cpp"
STORE="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-13_session"
LEAK="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
BODY="$LL/.git/MSG_kitdoc_links_llama_2026-11-13"
cd "$LL" || { echo "НЕ ЧИТАЛИ: нет дерева $LL"; exit 2; }
SHORT=$(git rev-parse --short HEAD)
git log -1 --format=%B >/tmp/kit415_body.txt
echo "=== скан тела $SHORT: байт=$(wc -c </tmp/kit415_body.txt) ==="
PYTHONIOENCODING=utf-8 PYTHONUTF8=1 python -X utf8 "$LEAK" --prose /tmp/kit415_body.txt
rc=$?
echo "rc(leakcheck body $SHORT)=$rc"
echo
PYTHONIOENCODING=utf-8 PYTHONUTF8=1 python -X utf8 "C:/Users/eXample/.qoder/skills/russian-commit-body-ritual/scripts/check_body.py" /tmp/kit415_body.txt --head
echo "rc(check_body --head)=$?"
cp "$BODY" "$STORE/msg-$SHORT.txt" && echo "артефакт: $STORE/msg-$SHORT.txt байт=$(wc -c <"$STORE/msg-$SHORT.txt")"
rm -f "$BODY"
echo "MSG_* в этом .git после уборки: $(ls "$LL"/.git/MSG_* 2>/dev/null | wc -l)"
echo "=== git status --porcelain ==="
git status --porcelain
