#!/bin/bash
# Что сейчас на машине и почему движок heretic не поднялся: процессы, порты, журналы очереди, лог движка.
set -u
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session"
OUT="$G/queue-state-2026-11-08b.txt"
{
  echo "== процессы: python / bash / движки, с родительми и командами =="
  powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { \$_.Name -match 'python|bash|strata|llama|sh\.exe' } | Select-Object ProcessId,ParentProcessId,Name,CreationDate,CommandLine | Format-List | Out-String -Width 400"
  echo "== кто слушает порты прогонов =="
  netstat -ano | grep -E "LISTENING" | grep -E ":809[0-9]|:810[0-9]" | tr -d '\r'
  echo "== журналы очереди: размер и время =="
  ls -l --time-style=+%H:%M E:/tmp/queue-*.log E:/tmp/queue-*.json 2>/dev/null | awk '{print $5, $6, $7}'
  echo "== хвосты живых журналов очереди =="
  for f in E:/tmp/queue-needle-heretic.log E:/tmp/queue-heretic-ub8k.log E:/tmp/queue-llmfan-llama.log E:/tmp/queue-stock-gpu-256.log; do
    echo "--- $f"
    tail -n 6 "$f" 2>/dev/null
  done
  echo "== лог движка heretic-q4km-96k: последние 40 строк =="
  tail -n 40 "C:/Projects/Strata-3060Ti/harness/logs/heretic-q4km-96k.log" 2>/dev/null
  echo "== журнал сервера иглы: строки с причиной отказа движка =="
  grep -E "did not start|error|Error|failed|out of memory|CUDA|abort" E:/tmp/needle-8099-server.log 2>/dev/null | tail -n 20
  echo "== очереди на диске: тот ли это экземпляр =="
  md5sum "E:/tmp/gpu_queue_run.sh" "$G/gpu_queue_2026-11-08.sh" E:/tmp/gpu-queue-2026-11-08*.log 2>/dev/null | head -8
  echo "== GPU/RAM =="
  nvidia-smi --query-gpu=utilization.gpu,memory.used,memory.free --format=csv,noheader
} > "$OUT" 2>&1
echo "written: $OUT"
wc -l "$OUT"
