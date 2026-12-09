#!/usr/bin/env bash
# sync1632_merges_2cycle_2026-11-16.sh — шаг 1 второго цикла синка 16.11: три мержа в staged,
# разбор конфликтов — руками после этого прогона (носитель только мержит и печатает инвентарь).
# В отличие от sync1617 здесь merge-base есть по обоим апстримам — replay не нужен.
# Коды выхода: 0 — все три мержа в staged (конфликты могут быть, инвентарь напечатан);
# 2 — префлайт не прошёл, ничего не тронуто.
set -u
E=/c/Projects/Strata-3060Ti/engine
LK=/c/Projects/Strata-3060Ti/llama-kit
LM="/e/eXample/Documents/Source/Github/Strata-3060Ti/llama-master"

echo '=== префлайт: HEAD-ы вчерашние, деревья чистые, мерж-состояний нет ==='
FAIL=0
[ "$(git -C $E rev-parse --short HEAD)" = "c50fb30e1" ] || { echo "ОТКАЗ: engine HEAD $(git -C $E rev-parse --short HEAD) != c50fb30e1"; FAIL=2; }
[ "$(git -C $LK rev-parse --short HEAD)" = "c9f6a82fe" ] || { echo "ОТКАЗ: llama-kit HEAD $(git -C $LK rev-parse --short HEAD) != c9f6a82fe"; FAIL=2; }
[ "$(git -C "$LM" rev-parse --short HEAD)" = "be116b9a0" ] || { echo "ОТКАЗ: llama-master HEAD $(git -C "$LM" rev-parse --short HEAD) != be116b9a0"; FAIL=2; }
for d in "$E" "$LK" "$LM"; do
  n=$(git -C "$d" status --porcelain | wc -l)
  [ "$n" -eq 0 ] || { echo "ОТКАЗ: $d грязно ($n записей)"; FAIL=2; }
  git -C "$d" rev-parse -q --verify MERGE_HEAD >/dev/null && { echo "ОТКАЗ: $d уже в состоянии мержа"; FAIL=2; }
done
[ $FAIL -eq 0 ] || { echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: ничего не тронуто"; exit 2; }
echo 'префлайт зелёный'

echo
echo '=== A. engine main <- upstream/main (c77572806, 45 коммита) ==='
git -C $E merge --no-commit --no-ff upstream/main > /e/tmp/sync1632-engine-merge.out 2>&1
echo "  merge rc=$? (1 с конфликтами — ожидаемо)"
git -C $E diff --name-only --diff-filter=U | sed 's/^/  конфликт: /'
echo "  staged путей: $(git -C $E status --porcelain | wc -l)"

echo
echo '=== B. llama kit-all-sync <- origin/master (6b01a4767, 27 коммита) ==='
git -C $LK merge --no-commit --no-ff origin/master > /e/tmp/sync1632-kitsync-merge.out 2>&1
echo "  merge rc=$?"
git -C $LK diff --name-only --diff-filter=U | sed 's/^/  конфликт: /'
echo "  staged путей: $(git -C $LK status --porcelain | wc -l)"

echo
echo '=== C. llama master <- origin/master ==='
git -C "$LM" merge --no-commit --no-ff origin/master > /e/tmp/sync1632-master-merge.out 2>&1
echo "  merge rc=$?"
git -C "$LM" diff --name-only --diff-filter=U | sed 's/^/  конфликт: /'
echo "  staged путей: $(git -C "$LM" status --porcelain | wc -l)"

echo
echo '=== сводка ==='
for d in "$E" "$LK" "$LM"; do
  echo "  $d: HEAD=$(git -C $d rev-parse --short HEAD) MERGE_HEAD=$(git -C $d rev-parse --short MERGE_HEAD 2>/dev/null || echo нет) конфликтов=$(git -C $d diff --name-only --diff-filter=U | wc -l)"
done
exit 0
