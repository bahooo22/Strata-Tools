#!/usr/bin/env bash
# Последовательная пересборка 9 образов tezamparser_rebus из сведённого rebus_master.
# Параллельная сборка (docker compose build без аргумента) 2026-09-24 убила buildkit
# и потянула за собой daemon-рестарт, поэтому ровно один target за вызов.
set -u

REPO="E:/eXample/Documents/Source/Github/Tezam.Parser/Tezam.Parser_rebus_master"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-09-24_session/build-41"
LOG="$OUT/summary.txt"
SERVICES="sources workflow aiservice moderation publishing analytics botgate"

free_commit_gb() {
  powershell.exe -NoProfile -Command \
    '[int]((Get-CimInstance Win32_OperatingSystem).FreeVirtualMemory/1MB)' 2>/dev/null \
    | tr -d '\r' | grep -E '^[0-9]+$' | tail -1
}

mkdir -p "$OUT"
cd "$REPO" || exit 1
echo "=== seq-build start $(date +%H:%M:%S) ===" >> "$LOG"

# Целое число ГБ: int печатается без десятичного разделителя, поэтому русская локаль
# не превращает "8,6" в мусор при разборе.
free_gb() {
  powershell.exe -NoProfile -Command \
    '[int]((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory/1MB)' 2>/dev/null \
    | tr -d '\r' | grep -E '^[0-9]+$' | tail -1
}

for s in $SERVICES; do
  # Ждём памяти: при 3 ГБ свободных core-сборка уронила Docker Desktop (wsl 0xc00000fd).
  # Гейт по двум метрикам: физическая >=7 ГБ и коммит >=10 ГБ.
  for _ in 1 2 3 4 5 6 7 8 9 10 11 12; do
    f=$(free_gb); c=$(free_commit_gb)
    if [ "${f:-0}" -ge 7 ] 2>/dev/null && [ "${c:-0}" -ge 10 ] 2>/dev/null; then break; fi
    echo "$s waiting (phys=${f:-?}GB commit=${c:-?}GB) $(date +%H:%M:%S)" >> "$LOG"
    sleep 30
  done

  start=$(date +%s)
  docker compose -p tezamparser_rebus build "$s" > "$OUT/$s.log" 2>&1
  rc=$?
  dur=$(( $(date +%s) - start ))
  # EXIT=0 сам по себе ничего не значит: ищем диагностику в самом логе.
  hits=$(grep -Eci '^ *E:[0-9]+ |error CS|ERR\[|failed to|Err:[ ]|The build failed' "$OUT/$s.log" || true)
  echo "$s rc=$rc ${dur}s diag=$hits phys=$(free_gb)GB commit=$(free_commit_gb)GB $(date +%H:%M:%S)" >> "$LOG"
  # Пауза: дать памяти осесть перед следующей сборкой.
  sleep 45
done

echo "=== seq-build done $(date +%H:%M:%S) ===" >> "$LOG"
docker images --format '{{.Repository}}:{{.Tag}} {{.CreatedSince}}' >> "$LOG"
