#!/bin/bash
# git add по имени, пересъёмка cached numstat, полный diff в файл для написания тела.
set -u
H=/c/Projects/Strata-3060Ti/harness
cd "$H" || { echo "NO HARNESS"; exit 1; }
git add -- reports/profiles.md 2>&1
echo "rc_add=$?"
echo "== status --short =="
git status --short
echo "== diff --cached --numstat =="
git diff --cached --numstat
echo "== diff --cached -> /e/tmp/profiles_staged_diff.txt =="
git diff --cached -- reports/profiles.md > /e/tmp/profiles_staged_diff.txt 2>&1
echo "rc_dump=$?"
wc -l /e/tmp/profiles_staged_diff.txt
