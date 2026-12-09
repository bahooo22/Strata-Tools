#!/bin/bash
# Где версионируются витринные docs/: проверяем engine-репозиторий и ищем другие .git рядом.
echo "== engine: tracked docs/measurements =="
git -C "C:/Projects/Strata-3060Ti/engine" ls-files 2>&1 | grep -c "^docs/"
git -C "C:/Projects/Strata-3060Ti/engine" ls-files 2>&1 | grep "grid-2026-11-08" | head -5
echo
echo "== engine: status (кратко) =="
git -C "C:/Projects/Strata-3060Ti/engine" status -sb 2>&1 | head -25
echo
echo "== .git каталоги в E:/eXample/Documents/Source/Github (глубина 3) =="
find "E:/eXample/Documents/Source/Github" -maxdepth 3 -name ".git" 2>/dev/null | head -30
