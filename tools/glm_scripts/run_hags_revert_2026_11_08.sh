#!/usr/bin/env bash
# HAGS: контроль в свежей сессии после возврата HwSchMode=1 — отделяет HAGS от эффекта перезагрузки.
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session"
OUT="$G/hags-revert-run.txt"

{
  echo "== HwSchMode и карта =="
  powershell -NoProfile -Command "\$v=(Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\GraphicsDrivers' -Name HwSchMode -ErrorAction SilentlyContinue).HwSchMode; 'HwSchMode=' + \$v"
  nvidia-smi --query-gpu=memory.used,memory.free,driver_version --format=csv,noheader
  for i in 1 2 3; do
    echo "== прогон $i =="
    "$PY" -X utf8 "$S/live_strata.py" strata-kat-iq4xs-96k-base 2048 260000 8083 512
    echo "rc=$?"
  done
} > "$OUT" 2>&1
echo "written: $OUT"
grep -E "HwSchMode|engine:|rc=" "$OUT" | tail -n 10
