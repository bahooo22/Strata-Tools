#!/bin/bash
# Мера геометрии KV + leakcheck по самому скрипту меры.
# Артефакт пишется в UTF-8: без PYTHONIOENCODING вывод уезжает в кодовую страницу консоли (cp1251)
# и файл потом нечитаем; числа от этого не меняются, но первичник обязан быть читаемым.
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
M="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/probe_kv_geometry_2026_11_08.py"
LEAK="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session/kv-geometry-2026-11-08.txt"
export PYTHONIOENCODING=utf-8
"$PY" "$M" > "$OUT" 2>&1
rc_probe=$?
echo "rc_probe=$rc_probe"
echo "--- leakcheck скрипта меры"
"$PY" "$LEAK" "$M"
echo "rc_leak=$?"
echo "--- leakcheck артефакта"
"$PY" "$LEAK" "$OUT"
echo "rc_leak_out=$?"
