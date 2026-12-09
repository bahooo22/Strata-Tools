#!/bin/bash
# Разбираемся, где в git живут документы docs/: junction harness/docs, ls-files, репозиторий в рабочем каталоге.
R="C:/Projects/Strata-3060Ti"
W="E:/eXample/Documents/Source/Github/Fork/gpu-unlock"
echo "== рабочий каталог сессии =="
ls -la "$W" 2>&1 | head -30
echo
echo "== rev-parse от рабочего каталога =="
git -C "$W" rev-parse --show-toplevel 2>&1
echo
echo "== harness/docs: что это =="
ls -la "$R/harness" 2>&1 | grep -i docs
echo
echo "== git -C harness ls-files docs =="
git -C "$R/harness" ls-files docs 2>&1 | head -20
echo
echo "== git -C harness check-ignore -v docs =="
git -C "$R/harness" check-ignore -v docs 2>&1
echo
echo "== .gitignore harness =="
cat "$R/harness/.gitignore" 2>&1
