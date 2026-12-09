#!/bin/bash
# Долг плана 16.11: чем на самом деле подтверждена широкая кодовая мерка.
# 1) что говорит архивный документ, на который ссылается план;
# 2) сухой прогон обоих режимов правильным вызовом (с --mode);
# 3) есть ли где-то задачи standard-v1 (узкий поиск по двум деревам, не по всему Github).
S="/e/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
PY="/c/Program Files/Python314/python.exe"
DOC="/c/Projects/Strata-3060Ti/docs/archive/2026-11-01_session/kv-quality-needle-code.md"
OUT="E:/tmp/code_exec_check2.txt"
{
  cd "$S" || exit 1
  echo "=== 1. архивный документ: чем мерка подтверждена в 01.11 ==="
  grep -n -i "unittest\|pass\|pytest\|dotnet\|автотест\|задач" "$DOC" | head -14

  echo "=== 2. dry-run probe (правильный вызов: с --mode) ==="
  "$PY" -X utf8 code_exec_2026-11-16.py --dry-run --mode probe --run huihui-q5km,kat-q5km,kat-iq4xs --window 160k 2>&1 | tail -14
  echo "dry-run probe rc=${PIPESTATUS[0]}"

  echo "=== 3. dry-run exec ==="
  "$PY" -X utf8 code_exec_2026-11-16.py --dry-run --mode exec --run huihui-q5km,kat-q5km,kat-iq4xs --window 160k 2>&1 | tail -14
  echo "dry-run exec rc=${PIPESTATUS[0]}"

  echo "=== 4. поиск standard-v1 по деревьям (узко) ==="
  find /c/Projects/Strata-3060Ti -maxdepth 4 -name "standard-v1*" 2>/dev/null
  find /e/eXample/Documents/Source/Github/Strata-3060Ti -maxdepth 4 -name "standard-v1*" 2>/dev/null
  echo "find rc=$?"
} > "$OUT" 2>&1
echo "записано в $OUT"
