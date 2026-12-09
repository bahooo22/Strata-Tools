#!/usr/bin/env bash
# Печатает список якорей блоков, объявленных в каждом из шести отчётов витрины,
# по два языка на отчёт. Read-only: ничего не пишется в рабочее дерево.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
P='C:/Projects/Strata-3060Ti'
for d in 2026-11-11-full-measurement-report 2026-11-11-strata-fork-report 2026-11-11-llama-fork-report; do
  for l in "" ".ru"; do
    f="$P/docs/reports/$d$l.md"
    [ -s "$f" ] || { echo "НЕТ ФАЙЛА $f"; continue; }
    printf '%s%s: ' "$d" "$l"
    grep -o '^<!-- [A-Z_]\+ -->' "$f" | sed 's/^<!-- //; s/ -->$//' | tr '\n' ' '
    printf ' (всего=%s)\n' "$(grep -c '^<!-- [A-Z_]\+ -->' "$f")"
  done
done
