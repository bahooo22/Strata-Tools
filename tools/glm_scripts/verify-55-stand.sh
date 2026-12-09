#!/usr/bin/env bash
# Замер #55 на живом стенде: ошибочный сбор не затирает здоровый снимок.
# Механизм: на время прогона habr.com резолвится в 127.0.0.1 ВНУТРИ контейнера core,
# поэтому WebsiteParser реально ловит Connection refused на том же ExternalId, под которым
# уже лежит здоровая строка. Откат выполняется всегда, включая ветку аварийного выхода.
#
# sed -i на /etc/hosts не работает (bind-mount: "Device or resource busy" на rename),
# поэтому файл переписывается на месте через временный.
#
# Счётчик уровней: консоль Serilog пишет "[HH:MM:SS ERR]", а не "| ERR |" — старый
# паттерн не совпадал ни с одной строкой и давал ложный ноль.
set -uo pipefail
cd "E:/eXample/Documents/Source/Github/Tezam.Parser/Tezam.Parser_rebus" || exit 1

RAW_ID=46f42d7e-6064-444b-a8f6-c280882d30f3
SRC_ID=4939a427-9d23-4db8-8f92-0fbab1f22dd3
MARKER='не перезаписано'
psql_core() { docker exec tezam-rebus-postgres sh -c "psql -U \"\$POSTGRES_USER\" -d Tezam.Parser.CoreDB -Atc \"$1\""; }

fingerprint() {
  psql_core "select 'hash='||substring(\"ContentHash\" from 1 for 16)||' len='||length(\"RawBody\")||' md5='||md5(\"RawBody\")||' job='||\"ParserJobId\"||' st='||\"RawContentStatus\" from raw_contents where \"Id\"='$RAW_ID'"
}

rollback() {
  docker exec tezam-rebus-core sh -c 'grep -v "^127.0.0.1[[:space:]]habr.com$" /etc/hosts > /tmp/h.new && cat /tmp/h.new > /etc/hosts && rm -f /tmp/h.new'
  echo "=== ОТКАТ: hosts ==="; docker exec tezam-rebus-core sh -c 'cat /etc/hosts | wc -l; getent hosts habr.com'
}
trap rollback EXIT

echo "=== ДО: отпечаток здорового снимка ==="; fingerprint
docker exec tezam-rebus-core sh -c 'printf "127.0.0.1\thabr.com\n" >> /etc/hosts && getent hosts habr.com' || exit 1

START=$(date -u +%Y-%m-%dT%H:%M:%SZ); echo "=== START=$START ==="
# Первый факт не дожидается разбора: между сбоем и проверкой отпечатка не влезает ни один
# легальный сбор, поэтому именно он даёт чистое «строка не тронута».
dotnet test Tezam.Parser.BotEmulator -m:1 --no-build \
  --filter FullyQualifiedName~PipelineFullFlowTests.PipelineTest_Website_ShouldLaunchAndReachWorkflow 2>&1 | tail -4

for _ in $(seq 1 24); do
  if [ "$(docker logs --since "$START" tezam-rebus-core 2>&1 | grep -c "$MARKER")" -ge 1 ]; then break; fi
  sleep 5
done

echo "=== ПОСЛЕ: отпечаток (обязан совпасть с ДО, включая job=) ==="; fingerprint
echo "=== живые снимки по ключу (обязан быть один, без Failed-вставки) ==="
psql_core "select \"Id\"||' '||\"RawContentStatus\" from raw_contents where \"SourceId\"='$SRC_ID' and \"IsDeleted\"=false"
echo "=== задание и сага ==="
psql_core "select \"Id\"||' '||\"ParserJobStatus\"||' retry='||\"RetryCount\"||'/'||\"MaxRetries\"||' '||coalesce(\"LastError\",'-') from parser_jobs where \"CreatedAt\" >= '$START' order by \"CreatedAt\""
docker exec tezam-rebus-postgres sh -c "psql -U \"\$POSTGRES_USER\" -d Tezam.Parser.WorkflowDB -Atc \"select \\\"TaskType\\\"||' '||\\\"Status\\\" from content_tasks where \\\"SourceId\\\"='$SRC_ID' and \\\"CreatedAt\\\" >= '$START' order by \\\"CreatedAt\\\"\""
echo "=== лог core за окном ==="
docker logs --since "$START" tezam-rebus-core 2>&1 | grep -E "ошибкой загрузки|HTTP-ошибка|окончательно провалено|обновлён|ContentProcessedV1|завершено" | head -10

echo "=== счётчики по девяти контейнерам (корректный паттерн уровней) ==="
for c in core sources workflow aiservice moderation publishing analytics identity botgate; do
  n=$(docker logs tezam-rebus-$c 2>&1 | grep -c "23505")
  e=$(docker logs tezam-rebus-$c 2>&1 | grep -cE "\[[0-9:]{8} (ERR|FTL)\]")
  echo "$c 23505=$n ERR+FTL=$e"
done
