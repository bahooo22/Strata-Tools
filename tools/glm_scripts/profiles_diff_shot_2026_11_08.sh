#!/bin/bash
# Снимает diff profiles.md и staged-numstat для тела коммита; плюс gate витрины.
H="C:/Projects/Strata-3060Ti/harness"
OUT="E:/tmp/profiles_diff_20261108.txt"
git -C "$H" diff -- reports/profiles.md > "$OUT" 2>&1
echo "diff rc=$?"
wc -lc "$OUT"
echo
echo "== numstat до add =="
git -C "$H" diff --numstat -- reports/profiles.md
echo
echo "== check_body.py: как считать =="
head -40 "C:/Users/eXample/.qoder/skills/russian-commit-body-ritual/scripts/check_body.py"
