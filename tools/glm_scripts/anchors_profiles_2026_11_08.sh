#!/bin/bash
# Номера строк-якорей правок в profiles.md (для ссылок вида (:NNN) в теле коммита).
set -u
F=/c/Projects/Strata-3060Ti/harness/reports/profiles.md
grep -n -F "| окно | ub (флаг)" "$F" | cut -c1-60
grep -n -F "Строки 64k и 80k" "$F" | cut -c1-60
grep -n -F "переменные лежат в другом" "$F" | cut -c1-60
grep -n -F "точка не записана" "$F" | cut -c1-60
grep -n -F "физический чанк тот же 2048" "$F" | cut -c1-60
grep -n -F "## Итог 08.11.2026: этапы C, D, H" "$F" | cut -c1-70
grep -n -F "Замечание по гигиене" "$F" | cut -c1-60
echo "== сколько строк в новом разделе =="
awk 'NR>=298 && NR<=328' "$F" | wc -l
echo "== первичник C: tg/pp =="
grep -n -E "read in|generated in" /c/Projects/Strata-3060Ti/harness/logs/strata-kat-iq4xs-96k-n8.log | tail -20 | cut -c1-160
