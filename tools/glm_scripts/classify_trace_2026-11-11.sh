#!/usr/bin/env bash
# Трассировка решения по эталонному корпусу: лог в каталог сеанса, rc наружу.
set -u
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session"
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
cd C:/Projects/Strata-3060Ti || exit 2
python E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/classify_trace_2026-11-11.py \
  > "$OUT/classify-trace.log" 2>&1
RC=$?
echo "rc=$RC лог: classify-trace.log"
head -4 "$OUT/classify-trace.log"
exit $RC
