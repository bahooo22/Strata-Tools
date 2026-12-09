#!/bin/bash
# Короткая мерка русского зеркала после каждой правки: размер, leakcheck --prose rc,
# счётчики разделителей и маркеров, плюс вердикты мерки паритета чисел и ссылок по EN-базе.
set -u
R="E:/eXample/Documents/Source/Github/_work_with_llm/glm"
DOC="E:/eXample/Documents/Source/Github/Strata-3060Ti/docs/reports/2026-11-08-stock-vs-fork.ru.md"
BASE="E:/eXample/Documents/Source/Github/Strata-3060Ti/docs/reports/2026-11-08-stock-vs-fork.md"
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
MEASURE="$R/scripts/pair_number_parity_2026_11_08.py"
LK="/e/eXample/Documents/Source/Github/leakcheck/leakcheck.py"

ls -la "$DOC"
echo "строк: $(wc -l < "$DOC")"
PYTHONIOENCODING=utf-8 python "$LK" --prose "$DOC" > /e/tmp/ru_merka_leak.txt 2>&1
echo "leakcheck_rc=$?"
echo "десятичных_запятых: $(grep -o -E '[0-9],[0-9]' "$DOC" | wc -l)"
echo "маркеров_всего: $(grep -o '{{[^}]*}}' "$DOC" | wc -l)"
export PYTHONUTF8=1
"$PY" -X utf8 "$MEASURE" "$BASE" "$DOC" 2>&1 | grep -E "^(чисел|вердикт|  )" | sed 's/^/числа: /'
"$PY" -X utf8 "$MEASURE" --links "$BASE" "$DOC" 2>&1 | grep -E "^(ссылочных|вердикт|  )" | sed 's/^/ссылки: /'
