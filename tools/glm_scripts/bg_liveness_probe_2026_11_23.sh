#!/usr/bin/env bash
# Живость фона: процессы, журналы агентов, GPU. Только чтение, ничего не убивает.
set -u

echo "== процессы, которые могут грузить машину (имя, pid, cpu-секунды, старт) =="
powershell.exe -NoProfile -Command '
  $names = "python","py","cl","link","nvcc","ptxas","cicc","llama-server","strata","strata.exe","cmake","ninja","node","pwsh","git"
  Get-Process | Where-Object { $names -contains $_.ProcessName } |
    Select-Object ProcessName, Id,
      @{n="CpuSec";e={[math]::Round($_.CPU,1)}},
      @{n="Start";e={ try { $_.StartTime.ToLocalTime().ToString("HH:mm:ss") } catch { "?" } }},
      @{n="MB";e={[math]::Round($_.WorkingSet64/1MB)}} |
    Sort-Object CpuSec -Descending | Format-Table -AutoSize | Out-String -Width 200
' 2>&1 | sed '/^$/d'

echo
echo "== всего процессов в машине и из них узел Qoder =="
powershell.exe -NoProfile -Command '(Get-Process).Count; (Get-Process node -ErrorAction SilentlyContinue).Count' 2>&1

echo
echo "== GPU: кто занимает =="
nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv 2>&1 | head -12
nvidia-smi --query-gpu=utilization.gpu,memory.used,memory.total,power.draw --format=csv,noheader 2>&1

echo
echo "== журналы агентов: последние записи (mtime) =="
find "C:/Users/eXample/.qoder" -maxdepth 4 -name '*.output*' -newermt '-45 minutes' -printf '%TY-%Tm-%Td %TH:%TM:%TS %p\n' 2>/dev/null | sort | tail -20
echo "(пусто = за 45 минут ни один журнал агента не писался)"

echo
echo "== рабочие деревья: записи за последние 10 минут (живость съёмки/сборки) =="
find "C:/Projects/Strata-3060Ti" "E:/eXample/Documents/Source/Github/_work_with_llm/glm" -newermt '-10 minutes' -type f \
  \( -name '*.jsonl' -o -name '*.log' -o -name '*.txt' -o -name '*.json' -o -name '*.md' \) 2>/dev/null | head -25
echo "(список выше = что реально пишется прямо сейчас)"
