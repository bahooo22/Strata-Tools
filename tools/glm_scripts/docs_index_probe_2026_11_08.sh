#!/bin/bash
# Индексы docs: перечислены ли grid-2026-11-08 и 2026-11-08-stock-vs-fork.
set -u
D=/c/Projects/Strata-3060Ti/docs
echo "== файлы README в docs =="
ls "$D"/README*.md 2>/dev/null
echo "== упоминания 08.11 документов в README docs =="
grep -n -E "grid-2026-11-08|stock-vs-fork|2026-11-08" "$D"/README*.md 2>/dev/null | cut -c1-170
echo "== как выглядят строки измерений в индексе (пример) =="
grep -n -E "grid-2026-11-0[7]|measurements/" "$D"/README.md 2>/dev/null | cut -c1-170 | head -12
echo "== есть ли файл отчёта stock-vs-fork =="
ls -l "$D"/reports/2026-11-08-stock-vs-fork*.md 2>/dev/null | cut -c1-90
