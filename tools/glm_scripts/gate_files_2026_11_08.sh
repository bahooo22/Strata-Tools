#!/usr/bin/env bash
# Немедленная мерка по списку файлов, переданных аргументами.
# Для каждого: ls -la, строки, байты, проверка синтаксиса (.sh - bash -n, .py - py_compile, .bat/.ps1 - как есть)
# и leakcheck (gate_artifact.py). Ничего, кроме проверок, не запускает.
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
GLM="E:/eXample/Documents/Source/Github/_work_with_llm/glm"
GATE="$GLM/scripts/gate_artifact.py"

if [ "$#" -eq 0 ]; then
  echo "МЕРКА НЕ СНЯТА: файлы не переданы"
  exit 1
fi

bad=0
for p in "$@"; do
  echo "=== $p"
  if [ ! -f "$p" ]; then
    echo "НЕТ ФАЙЛА - мерка не снята"
    bad=$((bad + 1))
    continue
  fi
  ls -la "$p" | tr -s ' '
  echo "строк=$(wc -l < "$p") байт=$(wc -c < "$p")"
  case "$p" in
    *.sh) bash -n "$p"; echo "bash -n rc=$?" ;;
    *.py) "$PY" -X utf8 -m py_compile "$p"; echo "py_compile rc=$?" ;;
  esac
  "$PY" -X utf8 "$GATE" "$p"
  echo "leakcheck rc=$?"
  done
echo "файлов без мерки: $bad"
[ "$bad" -eq 0 ] || exit 1
