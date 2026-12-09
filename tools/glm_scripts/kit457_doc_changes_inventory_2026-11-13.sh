#!/usr/bin/env bash
# Инвентарь незакоммиченного для коммита документации: состав, numstat, верхние коммиты.
# Дерево общее с параллельными диалогами, поэтому ничего не добавляю и не чищу - только читаю.
set -u
E="C:/Projects/Strata-3060Ti/engine"
L="C:/Projects/Strata-3060Ti/llama.cpp"

echo "=== engine: git status --short ==="
git -C "$E" status --short
echo
echo "=== engine: numstat по изменённым ==="
git -C "$E" diff --numstat
echo
echo "=== engine: HEAD ==="
git -C "$E" log -1 --format="%h %s"
echo
echo "=== llama.cpp: git status --short ==="
git -C "$L" status --short
echo
echo "=== llama.cpp: numstat ==="
git -C "$L" diff --numstat
echo
echo "=== llama.cpp: HEAD ==="
git -C "$L" log -1 --format="%h %s"
echo
echo "=== llama.cpp: ветка ==="
git -C "$L" rev-parse --abbrev-ref HEAD
