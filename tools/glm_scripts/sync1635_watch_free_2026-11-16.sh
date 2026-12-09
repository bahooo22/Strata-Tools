#!/usr/bin/env bash
# sync1635_watch_free_2026-11-16.sh — монитор «бинарники свободны»: каждые 120 с проверяет,
# что ни strata-q36, ни llama-server не в списке процессов; печатает ОДНУ строку-событие и выходит.
# Коды: 0 — сигнал «свободно»; 2 — мерка не состоялась (tasklist пуст или с ошибкой).
set -u
while true; do
  tl=$(tasklist //NH //FO CSV 2>/dev/null) || { echo "МОНИТОР НЕ СОСТОЯЛСЯ: tasklist вернул ошибку"; exit 2; }
  [ -n "$tl" ] || { echo "МОНИТОР НЕ СОСТОЯЛСЯ: пустой вывод tasklist"; exit 2; }
  n=$(printf '%s\n' "$tl" | awk -F'","' '{print $1}' | grep -icE 'strata-q36|llama-server')
  if [ "$n" -eq 0 ]; then
    echo "СВОБОДНО: в списке процессов нет ни strata-q36, ни llama-server — можно идти в шаг 2 (сборка)"
    exit 0
  fi
  sleep 120
done
