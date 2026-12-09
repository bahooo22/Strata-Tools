#!/usr/bin/env bash
# Живая проверка #53 на пересобранном стенде: состояние контейнеров, ожидание базы (#48),
# пробы health всех девяти с хоста, переходы статусов RawContent (#51/#55) и дедупликация (#49).
# Ничего не меняет: только читает docker ps/logs, HTTP GET и агрегатные выборки из БД.
#
# Проверенные пути (не угадывать снова):
#   - health: восемь сервисов маппят MapHealthChecks("/health/aspnet") в своих
#     Definitions/Health/HealthDefinition.cs:34 (Sources — исключение), BotGate добавляет
#     "/health" (:38), Workflow — ещё "/health/ready" и "/health/live".
#     У Sources свой Endpoints/HealthEndpoints.cs:33 с группой "/health" (возвращает DTO),
#     поэтому для него "/health/aspnet" = 404 это норма, а не дефект.
#   - DatabaseStartup.WaitUntilReadyAsync (Tezam.Parser.Shared/Startup/DatabaseStartup.cs:66-71)
#     печатает строку успеха ТОЛЬКО при attempt > 1: готовая сразу база даёт молчание,
#     и это штатный сценарий, а не отсутствие фикса.
#   - raw_contents.RawContentStatus в PostgreSQL имеет тип text, а не int: фильтры по
#     цифре падают с «operator does not exist: text = integer».
set -u

OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-09-26_session/verify-53"
LOG="$OUT/report.txt"
mkdir -p "$OUT"
: > "$LOG"

# Порт на хосте = контейнерный + 1000; соответствие берём из AGENTS.md, не из порядка списка.
PORTS="identity:11001 core:11002 aiservice:11003 moderation:11004 publishing:11005 sources:11006 workflow:11007 botgate:11008 analytics:11009"
SERVICES="identity core aiservice moderation publishing sources workflow botgate analytics"

fail=0

echo "=== 1. контейнеры: состояние и счётчик перезапусков ===" >> "$LOG"
docker ps -a --filter "name=tezam-rebus" --format '{{.Names}} | {{.Status}}' >> "$LOG" 2>&1
docker inspect -f '{{.Name}} restarts={{.RestartCount}} started={{.State.StartedAt}}' \
  $(docker ps -aq --filter "name=tezam-rebus") 2>&1 | sort >> "$LOG"
for s in $SERVICES; do
  st=$(docker inspect -f '{{.State.Status}} {{.RestartCount}}' "tezam-rebus-$s" 2>/dev/null)
  case "$st" in
    running\ 0) : ;;
    *) echo "КРАСНОЕ: $s состояние='$st'"; fail=1 ;;
  esac
done

echo "" >> "$LOG"
echo "=== 2. ожидание базы (#48): строки DatabaseStartup по всем девяти ===" >> "$LOG"
echo "# успех печатается только при попытке > 1: «повтором=0 провал=0» = база была готова сразу" >> "$LOG"
for s in $SERVICES; do
  c="tezam-rebus-$s"
  ok=$(docker logs "$c" 2>&1 | grep -c "инициализация завершена с попытки")
  wait=$(docker logs "$c" 2>&1 | grep -c "недоступна (попытка")
  dead=$(docker logs "$c" 2>&1 | grep -c "так и не стала доступна")
  if [ "$dead" != "0" ]; then
    verdict="ПРОВАЛ — сервис не дождался базы"
    echo "КРАСНОЕ: $c $verdict"
    fail=1
  elif [ "$ok" != "0" ]; then
    verdict="дождался после повторов (доказательство ретрая в живом стенде)"
  elif [ "$wait" != "0" ]; then
    verdict="были повторы, строки успеха нет — требует разбора"
    echo "КРАСНОЕ: $c $verdict"
    fail=1
  else
    verdict="молчание: база готова с первой попытки (норма по коду)"
  fi
  echo "$c повтором=$wait успех_после_повтора=$ok провал=$dead — $verdict" >> "$LOG"
done

echo "" >> "$LOG"
echo "=== 3. пробы health каждого сервиса с хоста ===" >> "$LOG"
for pair in $PORTS; do
  s="${pair%%:*}"; p="${pair##*:}"
  # "/health/aspnet" — канонический путь восьми сервисов; "/health" — своя группа Sources
  # и дополнительный путь BotGate.
  for path in /health/aspnet /health; do
    code=$(curl -s -m 8 -o "$OUT/body" -w '%{http_code}' "http://127.0.0.1:$p$path" 2>/dev/null)
    body=$(tr -d '\r\n' < "$OUT/body" 2>/dev/null | head -c 90)
    echo "$s :$p $path -> ${code:-нет-ответа} ${body:-пусто}" >> "$LOG"
    [ "$code" = "200" ] && break
  done
  if [ "${code:-}" != "200" ]; then
    echo "КРАСНОЕ: $s не отдал 200 ни на /health/aspnet, ни на /health"
    fail=1
  fi
done
rm -f "$OUT/body"

echo "" >> "$LOG"
echo "=== 4. переходы статусов и ветки #51/#55 в логах core (шаблоны из RawContentStore.cs) ===" >> "$LOG"
# 90: ветка #55 (ошибочный снимок не затёр здоровый), 135: итог повторного сбора,
# 191: #49 (ParsedContent уже сохранены), 262 и 296: переходы статуса из #51.
docker logs tezam-rebus-core 2>&1 \
  | grep -E "не перезаписано, обновление и перепривязка пропущены|Снимок источника|статус .* → |уже сохранены — обработка продолжается" \
  | tail -20 >> "$LOG"
echo "снимков-повторов (#55): $(docker logs tezam-rebus-core 2>&1 | grep -c 'не перезаписано, обновление и перепривязка')" >> "$LOG"
echo "переходов статуса (#51): $(docker logs tezam-rebus-core 2>&1 | grep -cE 'RawContent Id=.*: статус ')" >> "$LOG"
echo "переиспользований ParsedContent (#49): $(docker logs tezam-rebus-core 2>&1 | grep -c 'уже сохранены — обработка продолжается')" >> "$LOG"
echo "# пусто до первой реальной сборки: контейнер core пересоздан, трафика ещё не было" >> "$LOG"

echo "" >> "$LOG"
echo "=== 5. снимки в БД по статусам, индексы и счётчик 23505 ===" >> "$LOG"
docker exec tezam-rebus-postgres psql -U postgres -d "Tezam.Parser.CoreDB" -t -A -c \
  "select coalesce(\"RawContentStatus\",'(пусто)') as status, count(*) from raw_contents where not \"IsDeleted\" group by 1 order by 2 desc;" \
  >> "$LOG" 2>&1
echo "-- индексы raw_contents (#49: уникальный ключ (SourceId, ExternalId) остаётся защитой, его обходит код, а не схема) --" >> "$LOG"
docker exec tezam-rebus-postgres psql -U postgres -d "Tezam.Parser.CoreDB" -t -A -c \
  "select indexname || ' | ' || indexdef from pg_indexes where tablename='raw_contents' order by 1;" \
  >> "$LOG" 2>&1
# Контракт #49 прямо противоположен удалению индекса: снимок ищется по (SourceId, ExternalId)
# (RawContentStore.cs:68-77) и при совпадении обновляется, поэтому уникальник обязан быть на месте,
# а 23505 в живом логе — обязан отсутствовать.
if ! docker exec tezam-rebus-postgres psql -U postgres -d "Tezam.Parser.CoreDB" -t -A -c \
     "select indexdef from pg_indexes where tablename='raw_contents' and indexname='IX_RawContents_Source_ExternalId';" \
     2>/dev/null | grep -qi unique; then
  echo "КРАСНОЕ: IX_RawContents_Source_ExternalId исчез — дедупликация #49 осталась без страховки"
  fail=1
fi
n23505=$(docker logs tezam-rebus-core 2>&1 | grep -c 23505)
echo "23505 в логе core: $n23505" >> "$LOG"
if [ "${n23505:-0}" != "0" ]; then
  echo "КРАСНОЕ: в логе core есть 23505 — повторный сбор снова роняет задание"
  docker logs tezam-rebus-core 2>&1 | grep 23505 | tail -3 >> "$LOG"
  fail=1
fi
echo "задания по статусам: " >> "$LOG"
docker exec tezam-rebus-postgres psql -U postgres -d "Tezam.Parser.CoreDB" -t -A -c \
  "select coalesce(\"ParserJobStatus\",'(пусто)') as status, count(*) from parser_jobs where not \"IsDeleted\" group by 1 order by 2 desc;" \
  >> "$LOG" 2>&1

echo "" >> "$LOG"
echo "=== 6. ошибки уровня fatal/unhandled по всем девяти (кроме ожидаемого шума) ===" >> "$LOG"
# Консоль Serilog печатает уровень внутри скобок вместе со временем («[23:03:37 ERR]»), а
# текст ASP.NET — «An unhandled exception» в нижнем регистре. Прежний паттерн
# «Unhandled exception|\.NET Version|\[FTL\]» не матчил ни одной строки, поэтому «ноль fatal
# у всех девяти» печатался всегда — это была проверка, которая ничего не меряла.
FATAL_RE="\[[0-9:]{8} FTL\]|[Uu]nhandled exception|\.NET Version"
ERR_RE="\[[0-9:]{8} (ERR|FTL)\]"
for s in $SERVICES; do
  c="tezam-rebus-$s"
  n=$(docker logs "$c" 2>&1 | grep -Ec "$FATAL_RE" || true)
  e=$(docker logs "$c" 2>&1 | grep -Ec "$ERR_RE" || true)
  echo "$c fatal=$n ERR+FTL=$e" >> "$LOG"
  if [ "${n:-0}" != "0" ]; then
    docker logs "$c" 2>&1 | grep -E "$FATAL_RE" | tail -3 >> "$LOG"
    echo "КРАСНОЕ: $c несёт fatal/unhandled ($n)"
    fail=1
  fi
done

echo "" >> "$LOG"
echo "=== ИТОГ ===" >> "$LOG"
if [ "$fail" -eq 0 ]; then
  echo "ЗЕЛЕНО: стенд на пересобранных образах жив, health/ожидание базы/индексы без замечаний" >> "$LOG"
else
  echo "ЕСТЬ КРАСНЫЕ ПУНКТЫ — см. строки КРАСНОЕ выше" >> "$LOG"
fi

cat "$LOG"
exit "$fail"
