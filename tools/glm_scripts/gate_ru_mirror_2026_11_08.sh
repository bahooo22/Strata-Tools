#!/bin/bash
# Мерка русского зеркала отчёта stock-vs-fork: размер в байтах и строках, код возврата
# канона leakcheck в режиме прозы, число оставшихся маркеров {{...}} с номерами строк.
set -u
F="E:/eXample/Documents/Source/Github/Strata-3060Ti/docs/reports/2026-11-08-stock-vs-fork.ru.md"
LK="/e/eXample/Documents/Source/Github/leakcheck/leakcheck.py"

ls -la "$F"
echo "строк: $(wc -l < "$F")"
PYTHONIOENCODING=utf-8 python "$LK" --prose "$F" > /e/tmp/ru_mirror_leak.txt 2>&1
echo "leakcheck_rc=$?"
grep -c . /e/tmp/ru_mirror_leak.txt | sed 's/^/строк_вывода_leakcheck: /'
grep -n '{{' "$F" | sed 's/^/маркер: /'
echo "всего_маркеров: $(grep -o '{{[^}]*}}' "$F" | wc -l)"
