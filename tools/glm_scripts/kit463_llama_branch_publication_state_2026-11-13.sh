#!/usr/bin/env bash
# Сколько коммитов локальной ветки bench-3060ti не опубликовано, и на что указывают ветки
# в самом форке llama.cpp. Только чтение: ls-remote и rev-list.
set -u
L="C:/Projects/Strata-3060Ti/llama.cpp"
echo "=== remote ==="
git -C "$L" remote -v | head -n 4
echo
echo "=== ветки форка на GitHub (только наши имена) ==="
git -C "$L" ls-remote --heads origin 2>&1 | grep -E "bench|kit|master|main" | head -n 20
echo
echo "=== локальные ветки ==="
git -C "$L" branch -vv | head -n 20
echo
echo "=== коммиты bench-3060ti, которых нет в origin/master ==="
git -C "$L" rev-list --count origin/master..bench-3060ti 2>/dev/null
echo "первые сверху:"
git -C "$L" log --oneline -n 6 bench-3060ti
