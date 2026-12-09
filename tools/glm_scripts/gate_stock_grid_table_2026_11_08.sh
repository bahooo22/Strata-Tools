#!/bin/bash
# Сводка стоковой сетки (медиана, min..max, число повторов, причины отказа) + selftest меры + leakcheck.
# Первичник для разделов 3 и 6 отчёта stock-vs-fork: повторность строк меряется здесь, а не на глаз.
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
M="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/stock_grid_table.py"
LEAK="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session/stock-grid-table-2026-11-08.md"
export PYTHONIOENCODING=utf-8
"$PY" "$M" --engine all --out "$OUT"
echo "rc_table=$?"
"$PY" "$M" --selftest
echo "rc_selftest=$?"
echo "--- leakcheck артефакта сводки"
"$PY" "$LEAK" "$OUT"
echo "rc_leak=$?"
