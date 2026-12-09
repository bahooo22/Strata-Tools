#!/usr/bin/env bash
# #53: последовательная пересборка девяти app-образов из сведённого rebus_master (5c27afe)
# и пересоздание контейнеров, чей образ реально изменился.
# Ровно один target за вызов: параллельная сборка без имени сервиса уже роняла buildkit и демон.
# Мера успеха — не rc, а смена SHA образа плюс диагностика в логе сборки.
set -u

REPO="E:/eXample/Documents/Source/Github/Tezam.Parser/Tezam.Parser_rebus_master"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-09-25_session/build-53"
LOG="$OUT/summary.txt"
SERVICES="identity core sources workflow aiservice moderation publishing analytics botgate"

mkdir -p "$OUT"
cd "$REPO" || exit 1

# int-печать: без десятичного разделителя, чтобы русская локаль не ломала разбор.
free_gb() {
  powershell.exe -NoProfile \
    '[int]((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory/1MB)' 2>/dev/null \
    | tr -d '\r' | grep -E '^[0-9]+$' | tail -1
}
free_commit_gb() {
  powershell.exe -NoProfile \
    '[int]((Get-CimInstance Win32_OperatingSystem).FreeVirtualMemory/1MB)' 2>/dev/null \
    | tr -d '\r' | grep -E '^[0-9]+$' | tail -1
}
image_sha() {
  docker images --format '{{.ID}}' "tezamparser_rebus-$1" 2>/dev/null | head -1
}

echo "=== build-53 start $(date +%H:%M:%S) head=$(git rev-parse --short HEAD) phys=$(free_gb)GB commit=$(free_commit_gb)GB ===" >> "$LOG"

for s in $SERVICES; do
  # Гейт по двум метрикам перед каждой сборкой: физическая >=7 ГБ и коммит >=10 ГБ.
  for _ in 1 2 3 4 5 6 7 8 9 10 11 12; do
    f=$(free_gb); c=$(free_commit_gb)
    if [ "${f:-0}" -ge 7 ] 2>/dev/null && [ "${c:-0}" -ge 10 ] 2>/dev/null; then break; fi
    echo "$s waiting (phys=${f:-?}GB commit=${c:-?}GB) $(date +%H:%M:%S)" >> "$LOG"
    sleep 30
  done

  before=$(image_sha "$s")
  start=$(date +%s)
  docker compose -p tezamparser_rebus build "$s" > "$OUT/$s.build.log" 2>&1
  rc=$?
  dur=$(( $(date +%s) - start ))
  hits=$(grep -Eci 'ERR\[|error CS|failed to|The build failed|cannot find' "$OUT/$s.build.log" || true)
  after=$(image_sha "$s")
  up="skipped"
  if [ "$rc" -eq 0 ] && [ -n "$after" ] && [ "$before" != "$after" ]; then
    docker compose -p tezamparser_rebus up -d "$s" > "$OUT/$s.up.log" 2>&1
    up="rc=$?"
  fi
  echo "$s build_rc=$rc ${dur}s diag=$hits sha=$before->$after up=$up phys=$(free_gb)GB commit=$(free_commit_gb)GB $(date +%H:%M:%S)" >> "$LOG"
  sleep 45
done

echo "=== build-53 done $(date +%H:%M:%S) ===" >> "$LOG"
docker ps -a --filter "name=tezam-rebus" --format '{{.Names}} {{.Status}}' >> "$LOG"
docker inspect -f '{{.Name}} restarts={{.RestartCount}}' $(docker ps -aq --filter "name=tezam-rebus") >> "$LOG"
