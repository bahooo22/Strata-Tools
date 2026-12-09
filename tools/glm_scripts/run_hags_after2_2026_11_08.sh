#!/usr/bin/env bash
# HAGS: два дополнительных прогона (итого три в состоянии HwSchMode=2).
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session"
OUT="$G/hags-after-run2.txt"

{
  echo "== HwSchMode =="
  powershell -NoProfile -Command "(Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\GraphicsDrivers' -Name HwSchMode -ErrorAction SilentlyContinue).HwSchMode"
  for i in 2 3; do
    echo "== прогон $i =="
    "$PY" -X utf8 "$S/live_strata.py" strata-kat-iq4xs-96k-base 2048 260000 8083 512
    echo "rc=$?"
  done
} > "$OUT" 2>&1
echo "written: $OUT"
grep -E "прогон|engine:|rc=" "$OUT" | tail -n 8
