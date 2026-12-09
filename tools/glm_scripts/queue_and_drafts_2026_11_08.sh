#!/bin/bash
# Состояние очереди GPU + наличие черновиков публикации помощницы.
set -u
G=/e/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session
echo "== черновики публикации =="
ls -l "$G"/publish-draft*.md "$G"/repro-inline*.md 2>/dev/null | awk '{print $5, $6, $7, $8, $9}'
echo "== все артефакты помощницы за сегодня (mtime > 11:00) =="
find "$G" -maxdepth 1 -name "*.md" -newermt "2026-11-08 11:00" -printf "%TY-%Tm-%Td %TH:%TM  %s  %p\n" 2>/dev/null | sort | tail -25
echo "== живые процессы движков/очереди =="
tasklist //FI "IMAGENAME eq llama-server.exe" 2>/dev/null | tail -n +3 | head -5
tasklist //FI "IMAGENAME eq strata-q36.exe" 2>/dev/null | tail -n +3 | head -5
tasklist //FI "IMAGENAME eq python.exe" 2>/dev/null | tail -n +3 | head -12
echo "== самые свежие журналы очереди =="
ls -l /e/tmp/gpu-queue-2026-11-08*.log 2>/dev/null | awk '{print $5, $6, $7, $8, $9}'
echo "== GPU сейчас =="
nvidia-smi --query-gpu=utilization.gpu,memory.used,memory.total --format=csv,noheader 2>/dev/null
