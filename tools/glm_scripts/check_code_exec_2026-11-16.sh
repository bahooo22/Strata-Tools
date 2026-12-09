#!/bin/bash
# Приёмка широкой кодовой мерки до того, как до неё дойдёт очередь 8: компиляция, selftest,
# сухой прогон по трём coder-моделям на старом и новом максимумах. GPU и профили не трогаются.
S="/e/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
PY="/c/Program Files/Python314/python.exe"
OUT="E:/tmp/code_exec_check.txt"
{
  cd "$S" || exit 1
  echo "=== 1. py_compile ==="
  "$PY" -X utf8 -m py_compile code_exec_2026-11-16.py
  echo "py_compile rc=$?"

  echo "=== 2. --selftest (задачи, саботаж, извлечение кода) ==="
  "$PY" -X utf8 code_exec_2026-11-16.py --selftest 2>&1
  echo "selftest rc=$?"

  echo "=== 3. --dry-run: три coder-модели, старое 160k и новое 160k ==="
  "$PY" -X utf8 code_exec_2026-11-16.py --dry-run --run huihui-q5km,kat-q5km,kat-iq4xs --window 160k 2>&1
  echo "dry-run rc=$?"

  echo "=== 4. есть ли эталонные задачи standard-v1 в дереве Страты ==="
  ls -d /c/Projects/Strata-3060Ti/bench/prompts/standard-v1 2>&1
  ls /c/Projects/Strata-3060Ti/bench/prompts/standard-v1 2>&1 | head -12
  echo "=== что подключает сам носитель (задачи из кода скрипта) ==="
  grep -n "TASKS\s*=\|^TASKS\|unittest\|pytest\|dotnet" code_exec_2026-11-16.py | head -12
} > "$OUT" 2>&1
echo "записано в $OUT"
