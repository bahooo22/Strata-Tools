#!/usr/bin/env bash
# Индекс и пересъёмка numstat для коммита «профили kit-all» в harness.
# Добавляются ровно шесть путей этого коммита; чужой scripts/gate_ram.ps1 не трогаем.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
H='C:/Projects/Strata-3060Ti/harness'

git -C "$H" add -- config/strata-kitall-96k-super.json config/strata-kitall-96k-fa-super.json \
  config/strata-kitall-128k-super.json config/strata-kitall-128k-fa-super.json \
  README.md README_en.md 2>&1 | sed 's/^/  /'
echo "rc_add=$?"

echo
echo "=== numstat индекса (только эти шесть путей) ==="
git -C "$H" diff --cached --numstat | sed 's/^/  /'

echo
echo "=== суммарно строк добавлено/удалено ==="
git -C "$H" diff --cached --numstat | awk '{a+=$1; d+=$2} END {printf "  +%d/-%d по %d путям\n", a, d, NR}'

echo
echo "=== status: что в индексе против unstaged ==="
git -C "$H" status --short | sed 's/^/  /'
