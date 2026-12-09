#!/bin/bash
# Съёмка стокового первичника llama (ветка «штатные флаги») для сверки отчёта stock-vs-fork.
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
M="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/dump_stock_rows_2026_11_08.py"
SES="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session"
"$PY" "$M" "$SES"/stock-llama-*-stock-gpu.jsonl
echo "rc_dump=$?"
