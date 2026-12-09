#!/bin/bash
# Состояние harness перед коммитом: что изменено, сколько строк, кто трогал.
H="C:/Projects/Strata-3060Ti/harness"
cd "$H" || { echo "cd failed rc=$?"; exit 1; }
echo "== branch/tip"
git status -sb | head -3
echo "rc=$?"
echo
echo "== diff --numstat (unstaged) =="
git diff --numstat
echo "rc=$?"
echo
echo "== untracked =="
git ls-files --others --exclude-standard | head -30
echo
echo "== последние 5 коммитов =="
git log --oneline -5
