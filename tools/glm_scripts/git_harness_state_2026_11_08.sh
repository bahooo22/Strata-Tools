#!/bin/bash
# Инвентарь перед коммитом по docs/harness: где репозиторий, что изменено, tip, numstat.
R="C:/Projects/Strata-3060Ti"
echo "== git rev-parse по $R =="
git -C "$R" rev-parse --show-toplevel 2>&1
echo "rc=$?"
echo
echo "== .git в docs и harness =="
ls -d "$R/.git" "$R/docs/.git" "$R/harness/.git" 2>&1
echo
echo "== git status -sb (корень $R) =="
git -C "$R" status -sb 2>&1 | head -40
echo
echo "== tip =="
git -C "$R" log --oneline -5 2>&1
echo
echo "== numstat рабочих изменений =="
git -C "$R" diff --numstat 2>&1
echo
echo "== размеры файлов на диске =="
for f in "$R/docs/measurements/grid-2026-11-08.md" "$R/docs/measurements/grid-2026-11-08.en.md" "$R/harness/reports/profiles.md"; do
  wc -lc "$f" 2>&1
done
