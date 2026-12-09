#!/bin/bash
# Подготовка коммита profiles.md: add, numstat из индекса, leakcheck по тронутым файлам.
# Коммита здесь нет — цифры сверяются с телом вручную до второго скрипта.
H="C:/Projects/Strata-3060Ti/harness"
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
LK="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
cd "$H" || exit 1

git add reports/profiles.md
echo "add rc=$?"

echo "== numstat из индекса (первичник для тела коммита) =="
git diff --cached --numstat
echo "numstat rc=$?"

echo
echo "== leakcheck: profiles.md =="
"$PY" -X utf8 "$LK" --prose reports/profiles.md
echo "leakcheck rc=$?"

echo
echo "== в индексе только profiles.md? =="
git diff --cached --name-only
echo "rc=$?"
