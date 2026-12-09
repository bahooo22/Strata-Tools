import io, sys

path = r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-09-24_session\emulator-report-2026-09-24.md"

with io.open(path, "r", encoding="utf-8", newline="") as f:
    text = f.read().replace("\r\n", "\n")

lines = text.split("\n")
starts = [i for i, l in enumerate(lines) if l.strip().startswith("Проверено: сборка всего решения —")]
if len(starts) != 1:
    print("marker hits:", starts)
    sys.exit(1)
s = starts[0]

new = """    Проверено: сборка BotEmulator — 0 ошибок и 1 предупреждение (древнее CS8766 в
    `MockTelegramBotClient`, к правке не относится). Прогон — ниже, в пункте 16.

16. Шаг 2 #40 закрыт замером, и замер начался с 401. Стек поднят из моего дерева через
    `-p tezamparser_rebus` (именно поэтому tom с данными и имена контейнеров сохранились; botgate
    поднимала отдельно — его образ собирается из чужой ветки, #41). Первый прогон зонда:
    «Workflow API ответил ошибкой на /api/v1/workflow-jobs/instances/paged: HTTP Unauthorized», в
    теле — `The issuer 'http://localhost:11001/' is invalid`. Это ровно то, чего не хватало: тест
    перестал имитировать проверку и честно упал на настоящем HTTP.

    Причина оказалась системной, а не тестовой. Эмулятор просил токен у опубликованного хост-порта
    (`Identity:Authority = http://localhost:11001`), а каждый resource-сервер валидирует `iss` по
    своему внутреннему `Identity__Authority = http://identity:10001`. OpenIddict берёт `iss` из
    заголовка `Host`, то есть у одного Identity два имени и доверенное только внутреннее. Замерено
    на живом стенде двумя запросами к `/connect/token` и запросом к workflow по каждому токену:
    без заголовка — `iss="http://127.0.0.1:11001/"` и 401; с `Host: identity:10001` —
    `iss="http://identity:10001/"` и 200 с реальным списком из 53 инстансов. Аудитория
    (`http://localhost:10007`) и скоупы проходили и раньше: блокировал только издатель.

    Почему этого не было видно: до нового зонда эмулятор не делал к контейнерам ни одного
    HTTP-вызова — `ISourceApiClient` подменён на `IntegrationSourceApiClient`, читающий источники из
    БД (`IntegrationEmulator.cs:136-138`). Зонд стал первым межпроцессным запросом и первым же нашёл
    границу.

    Сделано: исправление в эмуляторе, а не ослабление проверки. Прогон просит токен по внутреннему
    имени сети, а сокет подключает к 127.0.0.1 на опубликованный порт (в этом стеке он всегда
    внутренний + 1000) — `CreateIdentityHandler` подменяет primary handler именованного клиента
    `Identity`, делегат с `BaseAddress` остаётся из `HttpClientsDefinition`. Контейнеры не тронуты:
    ни одного изменения конфигов/образов, стек не перезапускался.

    Замер: инстанс `40667e0d-45bd-47bd-82a3-5eddb4f7d72e` со статусом `Pending` — 0,2 с от карточки
    «Пайплайн запущен» до саги, созданной другим процессом (публикация → RabbitMQ → потребитель
    Workflow → сага → чтение через API). Потолок ожидания сокращён с 90 с до 15 с —
    семидесятикратный запас на загруженную машину, а не оценка системы; фактическое время по-прежнему
    печатает `[probe]`. Прогон `PipelineFullFlowTests`: 1 пройден, 1 пропущен, 16,67 с; база прогона
    удалена (`DROP DATABASE "BotEmulator_1a22fdf1…" WITH (FORCE)`).

    Чего замер всё ещё не касается: терминальный статус саги и возврат `ContentPublishedV1` боту
    (`PipelineCompletion_NotImplemented` под Skip, нужен живой AI-бэкенд). И найденный продуктовый
    предел не решён: хост-процесс — Swagger разработчика, CI вне compose-сети, будущий бэкенд miniapp
    — не может авторизоваться ни в один сервис. Эмулятор обошёл границу ценой теста, а не системы,
    поэтому заведена задача #42: канонический `iss` на стороне Identity либо шлюз, но не список
    исключений в `ValidIssuers`."""

lines[s:] = new.split("\n")

title_old = "15. Шаг 2 #40: зонд доставки через границу процесса — написан, но не замерен."
title_new = "15. Шаг 2 #40: зонд доставки через границу процесса — написан."
hits = [i for i, l in enumerate(lines) if l.strip() == title_old]
if len(hits) == 1:
    lines[hits[0]] = lines[hits[0]].replace(title_old, title_new)
    print("title fixed")
else:
    print("title NOT touched:", hits)

out = "\n".join(lines).replace("\n", "\r\n")
with io.open(path, "w", encoding="utf-8", newline="") as f:
    f.write(out)

with io.open(path, "r", encoding="utf-8", newline="") as f:
    check = f.read()
print("written; CRLF =", check.count("\r\n"), "bare LF =", check.count("\n") - check.count("\r\n"))
