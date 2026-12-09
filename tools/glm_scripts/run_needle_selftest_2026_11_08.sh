#!/bin/bash
# Самопроверка починенной мерки иглы (#268) + снимок того, что осталось от прежнего прогона.
# Ничего на GPU не запускает: фиктивные HTTP-серверы живут в самом тесте.
set -u
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session"
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
OUT="$G/needle-selftest.txt"
{
  echo "== py_compile =="
  "$PY" -X utf8 -m py_compile "$S/needle_run.py" && echo "compile rc=0"
  echo "== selftest =="
  "$PY" -X utf8 "$S/needle_run_selftest_2026_11_08.py"
  echo "selftest rc=$?"
  echo "== что дала прежняя ветка иглы: JSONL и хвост журнала =="
  if [ -f E:/tmp/needle-heretic-96k.jsonl ]; then
    echo "строк в needle-heretic-96k.jsonl: $(wc -l < E:/tmp/needle-heretic-96k.jsonl)"
    tail -n 6 E:/tmp/needle-heretic-96k.jsonl
  else
    echo "нет E:/tmp/needle-heretic-96k.jsonl"
  fi
  echo "-- журнал сервера иглы (последние 25 строк) --"
  tail -n 25 E:/tmp/needle-8099-server.log 2>/dev/null
  echo "== живой ли ещё прогон иглы =="
  powershell -NoProfile -Command "Get-Process -Name python,strata-q36 -ErrorAction SilentlyContinue | Select-Object Id,ProcessName,StartTime | Format-Table -AutoSize | Out-String -Width 120"
  echo "== GPU и RAM сейчас =="
  nvidia-smi --query-gpu=utilization.gpu,memory.used,memory.free --format=csv,noheader
  powershell -NoProfile -Command "[math]::Round((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory/1MB,1)"
} > "$OUT" 2>&1
echo "written: $OUT"
tail -n 60 "$OUT"
