import io, sys

path = r"E:\eXample\Documents\Source\Github\Tezam.Parser\Tezam.Parser_rebus_master\docs\changelog-2026-09-20.md"

with io.open(path, "r", encoding="utf-8", newline="") as f:
    text = f.read().replace("\r\n", "\n")

lines = text.split("\n")

start = [i for i, l in enumerate(lines) if "`!Ok`" in l]
end = [i for i, l in enumerate(lines) if "workflow:11007," in l]
if len(start) != 1 or len(end) != 1:
    print("markers:", start, end)
    sys.exit(1)
s, e = start[0], end[0]
if e <= s or e - s > 20:
    print("bad span", s, e)
    sys.exit(1)

new = """Ответ на `!Ok` проваливает тест сразу, а не «подождём ещё»: молчаливый `catch`, превращавший отказ
транспорта в зелёный, и был исходным грехом мёртвого опроса. Тест переименован из
`ShouldLaunchAndConfirm` в `ShouldLaunchAndReachWorkflow`, потому что проверяет теперь и пересечение
границы процесса.

### Первый замер: издатель токена и 0,2 секунды до саги (#40, шаг 2 закрыт)

Зелёным зонд стал не сразу, и первая покраска была честнее любой имитации: «Workflow API ответил
ошибкой на /api/v1/workflow-jobs/instances/paged: HTTP Unauthorized» с телом
`{"error":"invalid_token","error_description":"The issuer 'http://localhost:11001/' is invalid"}`.
Тест дошёл до настоящего HTTP-разговора и упал на аутентификации — не на выдуманном пути и не на
закрытом порту, как в том самом мёртвом опросе.

Разобрался системный факт, а не деталь теста. Эмулятор просил токен у `http://localhost:11001`
(опубликованный хост-порт), а каждый resource-сервер валидирует `iss` по своему внутреннему
`Identity__Authority = http://identity:10001`. OpenIddict берёт `iss` из заголовка `Host`, то есть у
одного Identity два имени, и доверенное — только внутреннее. Проверено на живом стенде: два запроса
к `/connect/token` и по каждому токену — запрос к workflow. Без заголовка `iss` вышел
`http://127.0.0.1:11001/` и ответ 401; с `Host: identity:10001` — `iss` тот самый, внутренний, и 200
с реальным списком из 53 инстансов. Аудитория (`http://localhost:10007`) и скоупы проходили и раньше:
блокировал только издатель.

Почему этого не было видно раньше: HTTP-вызовов к контейнерам эмулятор до нового зонда не делал
вообще — `ISourceApiClient` в нём подменён на `IntegrationSourceApiClient`, который читает источники
из БД (`IntegrationEmulator.cs:136-138`). Зонд стал первым в истории эмулятора межпроцессным запросом
и первым же нашёл границу.

Исправление — в эмуляторе, и оно не ослабляет проверку. Прогон стал просить токен по внутреннему
имени сети (`Identity:Authority = http://identity:10001`), а сокет подключать к 127.0.0.1 на
опубликованный порт: в этом стеке он всегда внутренний + 1000 (`CreateIdentityHandler` подменяет
primary handler именованного клиента `Identity`, делегат с `BaseAddress` остаётся из
`HttpClientsDefinition`). Список доверенных издателей в контейнерах не тронут, образы не
пересобирались и стек не перезапускался: заменено только имя, под которым хост-процесс обращается к
тому же серверу.

Замер. Инстанс `40667e0d-45bd-47bd-82a3-5eddb4f7d72e` со статусом `Pending` найден на первом же
опросе — 0,2 с от карточки «Пайплайн запущен» до саги, созданной другим процессом. Потолок ожидания
сокращён с 90 с до 15 с: это семидесятикратный запас на загруженную машину, а не оценка системы, и
фактическое время по-прежнему печатает `[probe]`. Прогон `PipelineFullFlowTests`: 1 пройден,
1 пропущен, 16,67 с; база прогона удалена (`DROP DATABASE "BotEmulator_1a22fdf1…" WITH (FORCE)`).

Чего замер всё ещё не касается: терминальный статус саги и возврат `ContentPublishedV1` боту — это
`PipelineCompletion_NotImplemented` под Skip, ему нужен живой AI-бэкенд. Отдельно заведена задача на
продуктовый уровень находки: хост-процесс (разработчик со Swagger, CI вне compose-сети, будущий
бэкенд miniapp) не может авторизоваться ни в один сервис, потому что у Identity два имени, а
доверенное — только внутреннее. Это топология, а не баг тестов, и решаться должно либо каноническим
издателем, либо шлюзом, но не списком исключений в `ValidIssuers`."""

lines[s:e + 1] = new.split("\n")

title = "### Зонд доставки через границу процесса (#40, шаг 2) — написан, не замерен"
title_new = "### Зонд доставки через границу процесса (#40, шаг 2)"
titles = [i for i, l in enumerate(lines) if l == title]
if len(titles) == 1:
    lines[titles[0]] = title_new
    print("title fixed")
else:
    print("title NOT touched:", titles)

out = "\n".join(lines).replace("\n", "\r\n")
with io.open(path, "w", encoding="utf-8", newline="") as f:
    f.write(out)

with io.open(path, "r", encoding="utf-8", newline="") as f:
    check = f.read()
print("written; CRLF =", check.count("\r\n"), "bare LF =", check.count("\n") - check.count("\r\n"))
