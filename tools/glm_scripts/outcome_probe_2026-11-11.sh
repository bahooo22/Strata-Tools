#!/usr/bin/env bash
# Снимок разведки признака «итог сегмента» — лог в каталог сеанса, rc наружу.
set -u
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session"
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
cd C:/Projects/Strata-3060Ti || exit 2
python E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/outcome_probe_2026-11-11.py \
  > "$OUT/outcome-probe.log" 2>&1
RC=$?
echo "rc=$RC лог: outcome-probe.log"
head -5 "$OUT/outcome-probe.log"
exit $RC
