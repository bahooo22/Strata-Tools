#!/usr/bin/env bash
# Где срабатывает «явное указание в тексте»: тема человека или простыня ответа. Лог — в сеанс.
set -u
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session"
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
cd C:/Projects/Strata-3060Ti || exit 2
python E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/explicit_probe_2026-11-11.py \
  > "$OUT/explicit-probe.log" 2>&1
RC=$?
echo "rc=$RC лог: explicit-probe.log"
cat "$OUT/explicit-probe.log"
exit $RC
