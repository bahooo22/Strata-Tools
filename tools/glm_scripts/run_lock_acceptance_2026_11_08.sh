#!/usr/bin/env bash
# Приёмка замка одиночного экземпляра от помощницы: самотест без GPU + статус рабочего замка.
# Арт-файл: glm/2026-11-08_session/queue-lock-acceptance.txt
set -u
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm"
OUT="$S/2026-11-08_session/queue-lock-acceptance.txt"

{
  echo "== самотест gpu_queue_lock.sh (без GPU, отдельный каталог замка)"
  bash "$S/scripts/gpu_queue_lock.sh" --selftest
  echo "rc_selftest=$?"
  echo
  echo "== статус рабочего замка (ничего не создаёт и не удаляет)"
  bash "$S/scripts/gpu_queue_lock.sh" status
  echo "rc_status=$?"
  echo
  echo "== что лежит в E:/tmp/gpu-queue.lock"
  ls -l "E:/tmp/gpu-queue.lock" 2>&1 | head -5
  echo
  echo "== живой ли процесс очереди сейчас"
  tasklist //FI "IMAGENAME eq bash.exe" 2>&1 | head -12
} > "$OUT" 2>&1
echo "записано: $OUT"
wc -c < "$OUT"
