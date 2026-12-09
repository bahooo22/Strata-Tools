#!/bin/bash
# Съёмка состояния harness и numstat по reports/profiles.md перед git add.
set -u
H=/c/Projects/Strata-3060Ti/harness
cd "$H" || { echo "NO HARNESS"; exit 1; }
echo "== HEAD =="
git log -1 --format="%h %s"
echo "== status --short =="
git status --short
echo "== diff --numstat (до add) =="
git diff --numstat -- reports/profiles.md
echo "== diff (контекст правок) =="
git diff --stat -- reports/profiles.md
echo "== wc =="
wc -l -c reports/profiles.md
