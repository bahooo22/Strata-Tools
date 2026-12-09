#!/usr/bin/env bash
# Один прогон 96k KAT при HwSchMode=2: проверка, повторяется ли падение движка.
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session"
OUT="$G/hags-after-single.txt"

{
  echo "== HwSchMode и карта =="
  powershell -NoProfile -Command "(Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\GraphicsDrivers' -Name HwSchMode -ErrorAction SilentlyContinue).HwSchMode"
  nvidia-smi --query-gpu=memory.used,memory.free --format=csv,noheader
  echo "== прогон =="
  timeout 600 "$PY" -X utf8 "$S/live_strata.py" strata-kat-iq4xs-96k-base 2048 260000 8083 512
  echo "rc=$?"
  echo "== хвост лога движка =="
  tail -n 8 "C:/Projects/Strata-3060Ti/harness/logs/strata-kat-iq4xs-96k-base.log"
} > "$OUT" 2>&1
echo "written: $OUT"
tail -n 20 "$OUT"
