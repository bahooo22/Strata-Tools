#!/usr/bin/env bash
# #268: игла 96k на heretic Q4_K_M починенной меркой (гейт VRAM/RAM, ожидание loaded, повтор на 503).
# Один GPU-прогон: ничего параллельно не запускать. Лог — в дамп сеанса.
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session"
OUT="$G/needle-heretic-96k-run.txt"

{
  echo "== до старта: карта и RAM =="
  nvidia-smi --query-gpu=memory.used,memory.free,utilization.gpu --format=csv,noheader
  powershell -NoProfile -Command "[math]::Round((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory/1MB,1)"
  echo "== игла: cfg=strata-heretic-q4km-96k tokens=86589 port=8099 =="
  "$PY" -X utf8 "$S/needle_run.py" --cfg strata-heretic-q4km-96k --tokens 86589 --port 8099 \
    --runs 2 --max-tokens 64 --out E:/tmp/needle-heretic-96k.jsonl
  rc=$?
  echo "needle rc=$rc"
  echo "== JSONL =="
  if [ -f E:/tmp/needle-heretic-96k.jsonl ]; then
    echo "строк: $(wc -l < E:/tmp/needle-heretic-96k.jsonl), байт: $(wc -c < E:/tmp/needle-heretic-96k.jsonl)"
    cat E:/tmp/needle-heretic-96k.jsonl
  else
    echo "файла E:/tmp/needle-heretic-96k.jsonl нет"
  fi
  echo "== хвост журнала сервера =="
  tail -n 25 E:/tmp/needle-8099-server.log 2>/dev/null
  echo "== после: карта и RAM =="
  nvidia-smi --query-gpu=memory.used,memory.free --format=csv,noheader
  powershell -NoProfile -Command "[math]::Round((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory/1MB,1)"
} > "$OUT" 2>&1
echo "written: $OUT"
tail -n 40 "$OUT"
