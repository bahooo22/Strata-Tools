#!/bin/bash
# Быстрая мерка автоматики: синтаксис + полный selftest (включая порядок цикла и свежесть сайдечка).
# Логи — в каталог сеанса; код возврата снимается сразу после команды, не из пайпа.
set -u
DOCS="C:/Projects/Strata-3060Ti"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session"
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
cd "$DOCS" || exit 2

echo "=== компиляция ==="
python -m py_compile docs/inbox_autopilot.py
echo "rc(compile)=$?"

echo
echo "=== --selftest ==="
python docs/inbox_autopilot.py --selftest
echo "rc(selftest)=$?"
