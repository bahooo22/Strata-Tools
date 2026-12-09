#!/bin/bash
# Сравнение фактического набора флагов в бинарниках стока и форка.
# Контроль достоверности: заведомо существующий флаг обязан дать >0, заведомо выдуманный — 0.
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
M="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/probe_exe_flags.py"
STOCK="C:/Projects/Strata-3060Ti/engine-stock/build-stock/strata-q36.exe"
FORK="C:/Projects/Strata-3060Ti/engine/build/strata-q36.exe"
for exe in "$STOCK" "$FORK"; do
  echo "########## $exe"
  "$PY" -X utf8 "$M" "$exe" --flag native --flag kv-type --flag vram-reserve-mib \
    --flag att-mb --flag prefill --flag such-flag-does-not-exist
done
