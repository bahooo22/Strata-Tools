#!/usr/bin/env bash
# Сторож перехода W23: ждёт окончания очереди qwen4 (queue drained в логе очереди),
# гасит сервер 8197 и запускает этап nemotron (run_w23_nemotron.sh 8198).
set -u
QLOG=/f/tmp/w23-queue-1226.log
S=E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts
D=E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-26_session
LOG="$D/w23-watch.log"
say() { echo "[$(date +%H:%M:%S)] $*" | tee -a "$LOG"; }
say "watch started pid=$$"
while :; do
  if grep -q "queue drained" "$QLOG" 2>/dev/null; then say "queue drained detected"; break; fi
  alive=$(pwsh -NoProfile -Command "(Get-CimInstance Win32_Process | Where-Object { \$_.CommandLine -match 'run_w23_queue\.sh' } | Measure-Object).Count" 2>/dev/null | tr -d '\r ')
  if [ "${alive:-0}" = "0" ] 2>/dev/null; then say "queue process gone without 'queue drained'; exiting"; exit 1; fi
  sleep 300
done
sleep 10
pwsh -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { (\$_.Name -in @('python.exe','nohup.exe','strata.exe')) -and (\$_.CommandLine -match 'serve_qwen4|serve\.server|build-main-1226/strata') } | ForEach-Object { try { Stop-Process -Id \$_.ProcessId -Force } catch {} }" >/dev/null 2>&1
say "qwen4 server (8197) stopped; waiting for VRAM release"
sleep 15
bash "$S/run_w23_nemotron.sh" 8198 >> "$D/w23-nemotron-queue.log" 2>&1
say "nemotron queue finished rc=$?"
touch "$D/w23-nemotron.done"
