# Tools (инструменты) для локальной модели: ликбез и настройка

## Кто что делает

Модель **не выполняет** действия сама. Она получает список инструментов
(JSON-схемы: имя, описание, параметры) и в ответе может вернуть `tool_calls` —
«вызови `read_file` с `{"path": "README.md"}`». Выполняет вызов сервер или
клиент, результат возвращается в диалог, модель продолжает.

Для этого нужны три вещи:

1. модель, обученная tool-calling (Qwen3-Coder, Huihui abliterated — да;
   HauhauCS general — частично);
2. chat-шаблон с tools (`--jinja`, в наших сборках включён по умолчанию);
3. список инструментов — от сервера (встроенные/MCP) или от клиента.

## Три источника инструментов

| Источник | Как включить | Что даёт |
| --- | --- | --- |
| **Встроенные tools llama-server** | `--tools all` или `--tools read_file,write_file,...` | `read_file`, `write_file`, `edit_file`, `file_glob_search`, `grep_search`, `exec_shell_command`, `get_info` |
| **MCP-серверы** (stdio) | `--mcp-servers-config mcp.json` | любые инструменты по протоколу MCP; видны как `<server>_<tool>` |
| **Клиент** (Qoder, Cline, Roo Code, OpenWebUI) | настройки клиента | его собственные tools (файлы, терминал, git); сервер только проксирует |

Встроенные tools не требуют Node и ничего не устанавливают. MCP-серверы —
отдельные процессы (обычно Node/npx или Python).

## Быстрый старт: встроенные tools

```bat
llama-server.exe -m D:\Strata\models\coder30b\Huihui-Qwen3-Coder-30B-A3B-Instruct-abliterated.i1-Q4_K_M.gguf ^
  -c 40960 --n-cpu-moe 99 -ngl 99 -ctk q8_0 -ctv q8_0 ^
  --jinja --tools all --host 127.0.0.1 --port 8081 -t 4
```

Проверка: `GET http://127.0.0.1:8081/tools` — список; в веб-UI попросить
«прочитай README.md в папке проекта» или «найди все .bat в D:\Strata».

Безопасность: `--tools` даёт чтение/запись файлов и запуск команд с правами
сервера; CORS по умолчанию ограничивается localhost. Для изоляции:
`--tools-runtime docker:<image>` (контейнер) или `ssh:<target>`.

## MCP-серверы: где взять

MCP (Model Context Protocol) — стандарт: сервер читает JSON-RPC построчно из
stdin и отвечает в stdout. llama-server поддерживает **stdio-транспорт**.

Официальные пакеты (npm):

| Пакет | Версия | Назначение |
| --- | ---: | --- |
| `@modelcontextprotocol/server-filesystem` | 2.1.0 | доступ к папкам (чтение/запись/поиск) |
| `@modelcontextprotocol/server-memory` | 2.0.1 | граф знаний/память |

Каталоги: glama.ai/mcp, smithery.ai, mcp.so. Пакеты `server-git`,
`server-fetch`, `server-sqlite` в npm сейчас 404 — ищите сторонние аналоги
в каталогах.

Для запуска npm-серверов нужен Node.js (в этой системе его нет; версия
`v24.18.0` из окружения — runtime Qoder, не системный `node`). Альтернатива —
Python-сервер на официальном SDK (`pip install mcp`).

### Формат mcp.json (Cursor-совместимый)

```json
{
  "mcpServers": {
    "fs": {
      "command": "npx",
      "args": ["-y", "@modelcontextprotocol/server-filesystem", "D:\\Strata"],
      "timeout_ms": 30000
    }
  }
}
```

Запуск:

```bat
llama-server.exe -m <model.gguf> -c 40960 --n-cpu-moe 99 -ngl 99 ^
  -ctk q8_0 -ctv q8_0 --jinja --tools all ^
  --mcp-servers-config mcp.json --host 127.0.0.1 --port 8081 -t 4
```

Каждый сервер запускается один раз при старте (получить список tools), затем
по требованию при вызове. Инструменты видны как `fs_read_file`, `fs_write_file`
и т.д. `--mcp-servers-json '<JSON>'` — то же без файла.

`--ui-mcp-proxy` — отдельная вещь: разрешает браузерному Web UI обращаться к
удалённым MCP-серверам.

## Клиенты, которые дают tools сами

- **Qoder (BYOK)** — агентские tools (файлы, терминал, поиск); модель должна
  уметь tool-calling, сервер — OpenAI-совместимый.
- **Cline / Roo Code** (VS Code) — файловые и терминальные tools, работают с
  llama-server как OpenAI-провайдером.
- **OpenWebUI** — свои tools/функции и MCP-подключения.
- **Continue.dev** — автодополнение и чат с tools.

В этих клиентах отдельный `mcp.json` для llama-server не нужен: клиент сам
шлёт `tools` в запросе.

## Что выбрать на этой машине

1. Начать с `--tools all`: ноль установок, файлы и grep работают.
2. Если нужен доступ строго к одной папке или память между сессиями — MCP
   `server-filesystem` / `server-memory` (нужен Node).
3. Для агентного кодинга удобнее клиент (Qoder/Cline): он сам управляет
   инструментами и показывает подтверждения.

## OpenWebUI: подключение и tools

OpenWebUI — веб-чат; сам подключается к llama-server как OpenAI-совместимому
провайдеру и умеет MCP нативно с версии 0.6.31.

Установка (любой вариант):

```bat
:: Docker (порт 3000)
docker run -d -p 3000:8080 -v open-webui:/app/backend/data ^
  --name open-webui ghcr.io/open-webui/open-webui:main

:: или Python
pip install open-webui
open-webui serve
```

Подключение к llama-server: **Settings → Admin → Connections → OpenAI API**:

| Поле | Значение |
| --- | --- |
| Base URL | `http://127.0.0.1:8081/v1` (OpenWebUI на хосте) |
| | `http://host.docker.internal:8081/v1` (OpenWebUI в Docker) |
| API Key | любой непустой (например, `none`) |
| Model | id из `GET /v1/models` |

Tools: **Workspace → Tools** (Python-функции) или MCP — **Settings → Admin → MCP**
(нативно с 0.6.31); для stdio-серверов используется прокси MCPO.

Проверка: отправить «прочитай README.md из D:\Strata» — модель должна вернуть
tool-call, OpenWebUI покажет подтверждение и результат.

## Интернет: как дать модели веб

Модель сама в сеть не ходит. Нужен инструмент, который выполняет запрос:
поиск (выдаёт ссылки) или fetch (скачивает страницу и превращает в текст).

### Вариант A — OpenWebUI (проще всего, без ключей)

Web Search в OpenWebUI работает «из коробки» через встроенный DDGS
(DuckDuckGo): не нужен ни отдельный сервис, ни API-ключ.

1. Admin Panel → Settings → Web Search → включить, провайдер **DDGS**
   (по умолчанию). Для приватности — SearXNG в Docker и его URL в поле.
2. В чате включить веб-поиск (иконка «+» → Web Search) и спросить:
   «найди в интернете …». Модель получает сниппеты, затем может открыть
   страницу (Web Loader).
3. Если поиск молчит: Web Search → Concurrent Requests = 10; для SearXNG
   включить JSON-формат в `settings.yml`.

### Вариант B — MCP для llama-server (без OpenWebUI)

Два stdio-сервера на Python:

```bat
E:\eXample\Documents\Source\Github\Strata-3060Ti\engine\.venv\Scripts\pip install mcp-server-fetch duckduckgo-mcp-server
```

`mcp.json`:

```json
{
  "mcpServers": {
    "web": {
      "command": "E:\eXample\Documents\Source\Github\Strata-3060Ti\engine\.venv\Scripts\mcp-server-fetch.exe"
    },
    "ddg": {
      "command": "E:\eXample\Documents\Source\Github\Strata-3060Ti\engine\.venv\Scripts\duckduckgo-mcp-server.exe"
    }
  }
}
```

Запуск: добавить `--mcp-servers-config mcp.json` (рядом с `--tools all`).
Инструменты появятся как `web_fetch` и `ddg_search` в `GET /tools`.

### Вариант C — встроенный shell (уже есть)

`--tools all` даёт `exec_shell_command`; модель может выполнить `curl`.
Работает без установок, но это запуск произвольных команд с правами сервера —
только для доверенных сценариев, лучше с `--tools-runtime docker:<image>`.

### Ограничения

- Контекст 32k: страницы длинные, поэтому нужен fetch с обрезкой (MCP fetch
  отдаёт markdown, его можно резать) — иначе место кончится.
- Prompt injection: содержимое страниц может содержать инструкции; не давать
  модели одновременно веб и запись файлов без присмотра.
- Приватность: DDGS/SearXNG не требуют ключей; Brave/Google — требуют.

## Ошибка 500 «Failed to parse tool call arguments as JSON»

Симптом в логе llama-server:

```
operator (): got exception: {"error":{"code":500,
"message":"Failed to parse tool call arguments as JSON: ... invalid string:
missing closing quote; last read: '\"using System;\n...'"}}
```

Причина: модель вернула tool-call, но **аргументы — невалидный JSON**.
Самые частые случаи:

1. **Обрыв по лимиту**: `max_tokens`/`n_predict` кончился посреди строки —
   JSON не закрыт. Особенно когда модель пишет в аргумент целый файл.
2. **Экранирование**: неэкранированные кавычки, переводы строк, `\` или
   юникод внутри строки.
3. **Модель без нормального tool-calling**: general/uncensored файн-тюн
   (HauhauCS) хуже держит формат, чем Qwen3-Coder/Huihui.

llama-server парсит строго: ошибка JSON → HTTP 500, весь ответ теряется.

Что делать:

| Действие | Как |
| --- | --- |
| Увеличить лимит | `max_tokens` 2048–4096 в клиенте (не 256–512) |
| Сменить модель | Huihui-Qwen3-Coder-30B-A3B (обучен tools) вместо general |
| Дробить работу | просить файл частями/патчами, а не целиком в одном аргументе |
| Отключить парсинг | в запросе `"parse_tool_calls": false` — сервер вернёт сырой текст, tool_calls не будет |
| Проверить шаблон | `--jinja` включён (по умолчанию) |

Примечание: `parse_tool_calls` — поле тела запроса `/v1/chat/completions`
(`tools/server/server-schema.cpp`), а не флаг запуска сервера.

## Ошибка 500 «Failed to parse tool call arguments as JSON»

Симптом: сервер отвечает 500, в логе `n_tokens = 32767, truncated = 1`,
сообщение `missing closing quote` и длинный текст аргумента (код файла).

Причина: **контекст заполнен**. Модель начала tool-call с большим аргументом
(целый файл), генерация оборвалась на лимите 32767 токенов — JSON остался
незакрытым, и сервер не смог его распарсить. Это не сбой модели и не
настройка tool-парсера.

Решения:

1. Начать новый чат (история в 25k токенов уже съела почти весь контекст).
2. Добавить `--context-shift` (в этой сборке есть, по умолчанию выключен):
   при переполнении сервер сдвигает окно вместо обрыва. Включено в
   `scripts\run_coder_32k.bat`.
3. Просить файл частями («запиши первые 100 строк, потом продолжение») —
   tool-call с 2 КБ кода в одном аргументе на 32k рискован.
4. Для больших контекстов — 40k с `-ctk q4_0 -ctv q4_0` (KV 32k q8 у кодера
   занимает ~1.5 ГиБ, q4 вдвое меньше), но качество KV ниже.
