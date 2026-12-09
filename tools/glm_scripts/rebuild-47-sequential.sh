#!/usr/bin/env bash
# Последовательная пересборка образующих #47 сервисов из сведённого rebus_master.
# Ровно один target за вызов: параллельная сборка без имени сервиса уже роняла buildkit
# и демон. После каждой успешной сборки контейнер пересоздаётся тем же compose.
set -u

REPO="E:/eXample/Documents/Source/Github/Tezam.Parser/Tezam.Parser_rebus_master"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-09-25_session/build-47"
LOG="$OUT/summary.txt"
SERVICES="identity sources botgate workflow aiservice"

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
# Отпечаток образа до/после: сборка из «окна смерти» слоями не обновляется,
# поэтому молчаливое rc=0 без смены SHA — это не деплой.
image_sha() {
  docker images --format '{{.ID}}' "tezamparser_rebus-$1" 2>/dev/null | head -1
}

echo "=== build-47 start $(date +%H:%M:%S) phys=$(free_gb)GB commit=$(free_commit_gb)GB ===" >> "$LOG"

for s in $SERVICES; do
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
  # rc=0 сам по себе ничего не значит: ищем диагностику в логе.
  hits=$(grep -Eci 'ERR\[|error CS|failed to|The build failed|cannot find' "$OUT/$s.build.log" || true)
  after=$(image_sha "$s")
  up=""
  if [ "$rc" -eq 0 ] && [ -n "$after" ] && [ "$before" != "$after" ]; then
    docker compose -p tezamparser_rebus up -d "$s" > "$OUT/$s.up.log" 2>&1
    up="rc=$?"
  fi
  echo "$s build_rc=$rc ${dur}s diag=$hits sha=$before->$after up=$up phys=$(free_gb)GB commit=$(free_commit_gb)GB $(date +%H:%M:%S)" >> "$LOG"
  sleep 45
done

echo "=== build-47 done $(date +%H:%M:%S) ===" >> "$LOG"
docker ps -a --filter "name=tezam-rebus" --format '{{.Names}} {{.Status}}' >> "$LOG"
docker inspect -f '{{.Name}} rc={{.RestartCount}}' $(docker ps -aq --filter "name=tezam-rebus") >> "$LOG"
