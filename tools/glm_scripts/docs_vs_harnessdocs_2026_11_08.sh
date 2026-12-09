#!/bin/bash
# Сравниваем docs в корне стенда и harness/docs: один ли это каталог, что отслеживается.
R="C:/Projects/Strata-3060Ti"
echo "== верхний уровень R/docs =="
ls "$R/docs" 2>&1 | head -30
echo
echo "== верхний уровень R/harness/docs =="
ls "$R/harness/docs" 2>&1 | head -30
echo
echo "== есть ли grid-2026-11-08 в harness/docs =="
ls "$R/harness/docs/measurements" 2>&1 | grep -i "grid-2026-11" | head -5
echo
echo "== inode-идентификаторы каталогов: один ли это каталог =="
python -c "import os; a=os.stat(r'$R/docs'); b=os.stat(r'$R/harness/docs'); print('docs', a.st_ino, a.st_dev); print('harness/docs', b.st_ino, b.st_dev)"
echo
echo "== git -C harness status по docs =="
git -C "$R/harness" status -sb -- docs 2>&1 | head -20
