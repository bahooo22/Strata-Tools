#!/bin/bash
# Проверяем копию на E: — не она ли репозиторий витринных docs.
E="E:/eXample/Documents/Source/Github/Strata-3060Ti"
echo "== содержимое корня =="
ls "$E" 2>&1 | head -30
echo
echo "== git rev-parse =="
git -C "$E" rev-parse --show-toplevel 2>&1
echo
echo "== docs там же? =="
ls "$E/docs" 2>&1 | head -12
echo
echo "== git status по docs =="
git -C "$E" status -sb -- docs 2>&1 | head -20
echo
echo "== grid-файлы в E-копии =="
ls -la "$E/docs/measurements" 2>&1 | grep -i "grid-2026-11-0" | head -5
