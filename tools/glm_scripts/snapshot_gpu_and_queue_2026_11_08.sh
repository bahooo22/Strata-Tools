#!/bin/bash
# Полный снимок того, что занимает GPU и CPU прямо сейчас + весь журнал очереди 08.11b.
set -u
echo "===== nvidia-smi: процессы на GPU"
nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv 2>&1
echo
echo "===== nvidia-smi: утилита/память"
nvidia-smi --query-gpu=utilization.gpu,memory.used,memory.total --format=csv,noheader 2>&1
echo
echo "===== живые движки и python"
powershell.exe -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { \$_.Name -match 'llama-server|strata|python|cmd|powershell' } | Select-Object ProcessId,Name,CreationDate,CommandLine | Format-List | Out-String -Width 300" 2>&1 | sed '/^\s*$/d'
echo
echo "===== весь gpu-queue-2026-11-08b.log"
cat -A /e/tmp/gpu-queue-2026-11-08b.log 2>/dev/null | sed -e 's/\$$//' | head -n 200
