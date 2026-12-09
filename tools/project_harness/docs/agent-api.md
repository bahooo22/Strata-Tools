# Локальные модели как агент для внешних проектов

Движки llama.cpp и Strata предоставляют **OpenAI-совместимый HTTP**. «Агент» — это ваш проект:
он отправляет запросы (при необходимости с `tools`), получает `tool_calls`, выполняет инструменты
и присылает результаты. Модель сама команды не исполняет.

## Куда обращаться

| Сценарий | URL | Модель |
| --- | --- | --- |
| Страта напрямую | `http://127.0.0.1:8082/v1` | `kat-iq4xs`, `kat-q5`, `llmfan-q5` |
| llama.cpp напрямую | `http://127.0.0.1:8081/v1` | `kat-iq4xs`, `llmfan-q5`, `kat-q5` |
| через gateway (память, сжатие) | `http://127.0.0.1:8080/v1` | `kat-iq4xs-strata`, `llmfan-q5-llama` |

Ключ любой (`local`). Одновременно работает **один** бэкенд (32 ГБ RAM); gateway сам поднимает
нужный профиль: `POST /admin/api/launch {"slug": "strata-kat-iq4xs"}` (см. `/admin`).

## Пример: Python (openai SDK)

```python
from openai import OpenAI
c = OpenAI(base_url="http://127.0.0.1:8080/v1", api_key="local")
r = c.chat.completions.create(model="kat-iq4xs-strata", messages=[
    {"role": "user", "content": "Объясни, что делает gateway/store.py"},
])
print(r.choices[0].message.content)
```

## Пример: curl

```bash
curl -s http://127.0.0.1:8082/v1/chat/completions -H "Content-Type: application/json" \
  -d '{"model":"kat-iq4xs","messages":[{"role":"user","content":"привет"}],"max_tokens":64}'
```

## Агентский цикл (function calling)

Оба сервера поддерживают OpenAI `tools`: llama.cpp через Jinja-шаблон (`--jinja` включён по
умолчанию), Страта — встроенно. Gateway передаёт `tools`/`tool_choice` бэкенду как есть, но в
SQLite пишет только текст ответа, поэтому историю `tool`-сообщений ведёт клиент.

```python
tools = [{"type": "function", "function": {
    "name": "read_file", "description": "прочитать файл проекта",
    "parameters": {"type": "object", "properties": {"path": {"type": "string"}},
                   "required": ["path"]}}}]
r = c.chat.completions.create(model="kat-iq4xs-strata", tools=tools,
                              messages=[{"role": "user", "content": "Покажи README.md"}])
call = r.choices[0].message.tool_calls[0]
# ваш проект сам выполняет call.function.name/arguments и отправляет результат обратно
```

## Настройка Qoder-проекта (BYOK)

Settings → Models → Custom → OpenAI Compatible:

| Поле | Значение |
| --- | --- |
| Base URL | `http://127.0.0.1:8080/v1` (с памятью) или `http://127.0.0.1:8082/v1` |
| API key | `local` |
| Model | `kat-iq4xs-strata` (gateway) / `kat-iq4xs` (напрямую) |

## Таймауты и контекст

- 64k окно, заполнение реальным текстом: prefill 163 tok/s у IQ4_XS, TTFT ~5–6 мин; ставьте
  timeout клиента ≥ 600 с, иначе первый запрос оборвётся.
- Для чата с длинной историей — gateway на 8080 (граница пересборки и сжатие).
- Для длинных промптов на каждом шаге — llama.cpp (prefill в 2–3 раза быстрее Страты).
- Для короткого чата — Страта (decode быстрее).

## MCP

`engine/tools/strata_mcp.py` — MCP-сервер управления движком (статус, установка, запуск/остановка).
Чат через MCP не проксируется; для чата используйте OpenAI API выше.
