#!/bin/bash
# Ищем репозиторий для C:\Projects\Strata-3060Ti\docs: junction-метки и git-корни.
echo "== dir /a корня стенда (метки <JUNCTION>/<SYMLINK>) =="
cmd //c "dir /a C:\\Projects\\Strata-3060Ti" 2>&1 | sed -n '1,60p'
echo
echo "== git корень из docs =="
git -C "C:/Projects/Strata-3060Ti/docs" rev-parse --show-toplevel 2>&1
echo
echo "== .git на уровень выше и в docs/measurements =="
ls -d "C:/Projects/Strata-3060Ti/docs/.git" "C:/Projects/Strata-3060Ti/docs/measurements/.git" 2>&1
echo
echo "== git корень из glm =="
git -C "C:/Projects/Strata-3060Ti/glm" rev-parse --show-toplevel 2>&1
