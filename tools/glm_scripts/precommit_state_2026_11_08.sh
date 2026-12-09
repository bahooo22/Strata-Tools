#!/usr/bin/env bash
# Состояние harness-репозитория перед коммитом + жив ли ещё прогон llmfan на GPU.
set -uo pipefail

H="/c/Projects/Strata-3060Ti/harness"
E="/c/Projects/Strata-3060Ti"

echo "== harness: ветка, статус, numstat =="
git -C "$H" status -sb | head -20
echo "-- numstat (unstaged) --"
git -C "$H" diff --numstat | head -20
echo "-- последние 5 коммитов --"
git -C "$H" log --oneline -5

echo
echo "== versioned ли docs/ и engine-дерево =="
git -C "$E/docs" rev-parse --show-toplevel 2>&1 | head -2
git -C "$E/engine" rev-parse --show-toplevel 2>&1 | head -2
git -C "$E" rev-parse --show-toplevel 2>&1 | head -2

echo
echo "== кто держит GPU / python-процессы замера =="
nvidia-smi --query-gpu=memory.used,memory.total,utilization.gpu --format=csv,noheader 2>&1 | head -3
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { \$_.Name -match 'llama-server|strata|python' } | Select-Object ProcessId,Name,CreationDate | Format-Table -AutoSize" 2>&1 | head -25

echo
echo "== llmfan: размер и число точек первичника =="
J="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session/grid-llmfanq5-2026-11-08.jsonl"
if [ -f "$J" ]; then
  wc -c -l "$J"
  grep -c '"rc": 0' "$J" || true
  tail -n 4 "$J" | cut -c1-240
else
  echo "нет файла $J"
  ls -1 "E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session/" | grep -i llmfan | head -10
fi

echo
echo "== свободная RAM =="
powershell -NoProfile -Command "\$os=Get-CimInstance Win32_OperatingSystem; '{0:N2} GiB free of {1:N2}' -f (\$os.FreePhysicalMemory/1MB), (\$os.TotalVisibleMemorySize/1MB)" 2>&1 | head -3
