#!/usr/bin/env bash
# Живой замер #56 на стенде: ветка повторов ParserJob с паузой NextAttemptAt.
# Механизм отказа — как в #55: habr.com резолвится в 127.0.0.1 ВНУТРИ контейнера core,
# поэтому WebsiteParser ловит Connection refused, а ветка повторов отрабатывает штатно.
# Правки в базах нет: источниками влагает только сам эмулятор штатным путём.
# Откат /etc/hosts выполняется всегда, включая аварийный выход (trap).
#
# sed -i на /etc/hosts не работает (bind-mount: "Device or resource busy" на rename),
# поэтому файл переписывается на месте через временный.
set -uo pipefail
cd "E:/eXample/Documents/Source/Github/Tezam.Parser/Tezam.Parser_rebus" || exit 1

OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-09-26_session/verify-56/live-56-out.txt"
: > "$OUT"
say() { echo "$@" | tee -a "$OUT"; }

psql_core() { docker exec tezam-rebus-postgres sh -c "psql -U \"\$POSTGRES_USER\" -d Tezam.Parser.CoreDB -Atc \"$1\"" 2>&1; }

rollback() {
  docker exec tezam-rebus-core sh -c 'grep -v "^127.0.0.1[[:space:]]habr.com$" /etc/hosts > /tmp/h.new && cat /tmp/h.new > /etc/hosts && rm -f /tmp/h.new'
  say "=== ОТКАТ hosts: строк=$(docker exec tezam-rebus-core sh -c 'wc -l < /etc/hosts') резолв=$(docker exec tezam-rebus-core sh -c 'getent hosts habr.com || echo NO-RESOLVE') ==="
}
trap rollback EXIT

say "=== ДО: строк hosts=$(docker exec tezam-rebus-core sh -c 'wc -l < /etc/hosts') резолв=$(docker exec tezam-rebus-core sh -c 'getent hosts habr.com || echo NO-RESOLVE') ==="
say "=== ДО: заданий за сегодня=$(psql_core "select count(*) from parser_jobs where \"CreatedAt\" >= '2026-09-27 00:00:00+00'") ==="

docker exec tezam-rebus-core sh -c 'printf "127.0.0.1\thabr.com\n" >> /etc/hosts && getent hosts habr.com' >> "$OUT" 2>&1 || { say "НЕ УДАЛОСЬ поставить hosts-запись, выходим"; exit 1; }
say "=== hosts-запись стоит, резолв habr.com=$(docker exec tezam-rebus-core sh -c 'getent hosts habr.com') ==="

START=$(date -u +%Y-%m-%dT%H:%M:%SZ)
say "=== START=$START — запуск штатного сбора через эмулятор ==="

dotnet build Tezam.Parser.BotEmulator -m:1 -p:UseSharedCompilation=false >> "$OUT" 2>&1
say "build rc=$?"

dotnet test Tezam.Parser.BotEmulator -m:1 --no-build \
  --filter FullyQualifiedName~PipelineFullFlowTests.PipelineTest_Website_ShouldLaunchAndReachWorkflow >> "$OUT" 2>&1
say "test rc=$?"

say "=== опрос: ждём три попытки и терминальный провал (граница 7 мин) ==="
for i in $(seq 1 42); do
  sleep 10
  ROWS=$(psql_core "select to_char(\"CreatedAt\",\"HH24:MI:SS\")||' st='||\"ParserJobStatus\"||' retry='||\"RetryCount\"||'/'||\"MaxRetries\"||' next='||coalesce(to_char(\"NextAttemptAt\",\"HH24:MI:SS\"),'-')||' id='||\"Id\" from parser_jobs where \"CreatedAt\" >= '$START' order by \"CreatedAt\"")
  TERM=$(docker logs --since "$START" tezam-rebus-core 2>&1 | grep -c "окончательно провалено")
  say "--- проход $i (term=$TERM) ---"
  say "$ROWS"
  if [ "$TERM" -ge 1 ]; then say "=== терминальный провал зафиксирован на проходе $i ==="; break; fi
done

say "=== ЛОГ core за окном: попытки, паузы, терминал, публикация провала ==="
docker logs --since "$START" tezam-rebus-core 2>&1 | grep -E "Обработка задания|Ошибка задания|возвращено в очередь|окончательно провалено|ParsingFailedV1|ParserJob .* создан|Job created" >> "$OUT" 2>&1
say "(лог записан в файл)"

say "=== сага/задача в Workflow за окном ==="
docker exec tezam-rebus-postgres sh -c "psql -U \"\$POSTGRES_USER\" -d Tezam.Parser.WorkflowDB -Atc \"select to_char(\\\"CreatedAt\\\",'HH24:MI:SS')||' '||\\\"TaskType\\\"||' '||\\\"Status\\\" from content_tasks where \\\"CreatedAt\\\" >= '$START' order by \\\"CreatedAt\\\"\"" >> "$OUT" 2>&1

say "=== ИТОГОВЫЕ СЧЁТЧИКИ (девять контейнеров, корректный паттерн уровней) ==="
for c in core sources workflow aiservice moderation publishing analytics identity botgate; do
  e=$(docker logs tezam-rebus-$c 2>&1 | grep -cE "\[[0-9:]{8} (ERR|FTL)\]")
  say "$c ERR+FTL=$e"
done
say "=== финальные статусы заданий ==="
psql_core "select \"ParserJobStatus\", count(*) from parser_jobs group by 1 order by 1" >> "$OUT" 2>&1
say "готово, окно прогона=$START"
