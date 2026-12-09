#!/usr/bin/env bash
# Разбор ветвей раскладки по всему inbox — лог в каталог сеанса, rc наружу.
set -u
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session"
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
cd C:/Projects/Strata-3060Ti || exit 2
python E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/branch_audit_2026-11-11.py \
  > "$OUT/branch-audit.log" 2>&1
RC=$?
echo "rc=$RC лог: branch-audit.log"
head -20 "$OUT/branch-audit.log"
exit $RC
