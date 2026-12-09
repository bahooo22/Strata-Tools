#!/usr/bin/env bash
# Ожидание меры strata-ноги и укладка bin/ ровно после того, как она появилась.
# Носитель укладки - glm/scripts/knob5_bin_2026-11-17.ps1 -Lay (режим сам печатает отчёт в файл).
set -u
M='C:/Projects/Strata-3060Ti/dist/gpu-infer-kit-knob5'
LAY='E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/knob5_bin_2026-11-17.ps1'
OUT='E:/tmp/knob5_wait_lay.txt'
PS='C:/Users/eXample/AppData/Local/Microsoft/WindowsApps/pwsh.exe'
command -v pwsh >/dev/null 2>&1 && PS='pwsh'
: > "$OUT"
{
  echo "старт ожидания: $(date +%H:%M:%S)"
  OK=0
  for i in $(seq 1 480); do
    if [ -f "$M/build-measure.partial.json" ] || [ -f "$M/build-measure.json" ]; then OK=1; break; fi
    sleep 5
  done
  echo "циклов=$i (~$((i*5)) с) , мера=$OK"
  ls -la --time-style=+%H:%M "$M" | tail -8
  echo "конец ожидания: $(date +%H:%M:%S)"
  if [ "$OK" = "1" ]; then
    echo '== укладка =='
    "$PS" -NoProfile -ExecutionPolicy Bypass -File "$LAY" -Lay 2>&1 | tail -4
    echo "rc_lay=${PIPESTATUS[0]}"
  else
    echo 'МЕРЫ НЕТ - укладка НЕ запущена'
  fi
} >> "$OUT" 2>&1
