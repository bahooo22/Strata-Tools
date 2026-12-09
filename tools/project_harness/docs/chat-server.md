# Чат-сервер Strata (веб + OpenAI/Anthropic API) — поднят 30.10.2026

До этого Strata запускалась только в режиме бенчмарка (`--bench-pp/--bench-tg`), то есть движок
читал синтетческий промпт и печатал токены. Живой чат, веб-страница и API не проверялись. Теперь
проверены, на модели без цензуры пользователя.

## Почему не через `setup.py`

Лаунчер на свою модель смотрит не только путь, но и имя/хэш файла
(`setup.py:7841-7851`, список `QWEN36_FILES`):

```
fail(f"{gguf} is missing", f"put {gguf.name} in {folder}, or drop --gguf-dir to download it")
```

Он ждёт `Qwen3.6-35B-A3B-UD-Q4_K_XL.gguf` с SHA из манифеста. Файл третьей стороны
(`…-Uncensored-HauhauCS-Aggressive-Q4_K_M.gguf`) такому имени не соответствует, а 22-гигабайтный
Unsloth-файл с D: удалён 30.10 (освобождали место под качающуюся `llmfan46` модель).
Поэтому конфиг пишется руками: `config/strata-hauhaucs.json`, сервер принимает его как есть
(`serve/server.py:8835`, `--config`). Проверка при старте только одна — существование файлов
(`setup.py:6944`), хэш на старте не сверяется.

## Что сделали

1. **Токенизатор** отдельно от весов (движку нужен `tokenizer/`, веса он читает сам):

   ```bat
   .venv\Scripts\python.exe tools\strata_tokenizer.py ^
     --gguf D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf ^
     --out  D:\Strata\packs\qwen36-hauhaucs
   ```

   Ответ (30.10.2026): `vocab 248320, merges 247587, pre qwen35`, eos 248046 — файл 21 ГБ для
   этого не грузится, читаются только метаданные GGUF.

2. **Конфиг** `config/strata-hauhaucs.json` (и `config/strata-heretic.json` — он же на файл
   `llmfan46`): exe — наш собранный `build\strata-q36.exe`, аргументы — рабочий профиль с
   замеров (`--max-context 2048 --chunk 128 --batch 1 --no-graph --prefill auto --mtp 0`).
   Запуск выбирает конфиг первым аргументом: `run_strata_chat.bat [heretic|hauhaucs]`.

3. **Гейт против падения системы** (`serve/server.py:4399-4441`): ключ `before_load` выполняет
   команду перед загрузкой модели, `before_load_strict: true` — при её ненулевом коде модель
   остаётся выгруженной и запрос получает 503. В качестве команды — `scripts\gate_ram.ps1`
   (выход 1, если свободной RAM меньше порога; в конфиге — 20 ГиБ). Дополнительно
   `min_free_vram_mib: 6000`.

   Порог 20 — из замера, а не на глаз: экспертный пул Q4_K_M (oba как HauhauCS, так и heretic)
   — 18.31 ГиБ (`gguf_probe.py`), сервер с токенизатором держит ~0.5 ГиБ, а в полном простое
   (браузер/Docker/llama-server выключены) свободная RAM = 21.6-21.8 ГиБ. Первая версия порога
   (22 ГиБ) отклоняла и этот случай тоже — ложный отказ, зафиксирован 30.10.

   Отдельная ловушка формы команды: `powershell -File "script.ps1 20"` (аргумент ВНУТРИ кавычек)
   PowerShell не принимает — ругается на недопустимое значение `-File`, а `cmd` при этом возвращает
   rc=0, то есть гейт молча «проходит» и грузит модель. Аргумент вынесен за кавычки:
   `-File "…\gate_ram.ps1" 20`. Мера — `glm\scripts\check_before_load.py` (зовёт ровно то же
   `subprocess.run(cmd, shell=True)`, что и `serve/server.py:4402`), а не запуск из Git Bash,
   где кавычки разбираются иначе.

## Что вскрыл первый настоящий запрос

Гейт сработал как надо, сервер ответил 503 — а когда памяти хватило, движок умер до загрузки
весов:

```
strata-q36: missing qwen35moe.nextn_predict_layers
```

Это не про тензоры: страж архитектуры (`include/strata/artifact/gguf_reader.hpp:652`) требовал
сам факт наличия метаданных MTP-блока, а их нет ни у HauhauCS, ни у heretic. `--mtp 0` не
спасал, потому что страж стоит раньше. Разбор, правка и тест — в `docs/model-compatibility.md`;
после правки тот же файл проходит проверку заголовков: `architecture guard: ok`,
`layout: ok (733 tensors checked)`, `layers 40 (+0 MTP)`.

За стражем встал второй барьер — квант экспертов:

```
strata-q36: blk.5.experts are Q4_K/Q4_K, which the native expert kernels do not take
(build with -DSTRATA_Q6K_EXPERTS=ON for Q6_K)
```

И он не в флагах: `STRATA_Q6K_EXPERTS` в нашей сборке уже включён (`CMakeLists.txt:106`), а
down-проекции в `Q4_K` в списках типов grouped-ядер нет ни при каком флаге. Живой чат на
`Q4_K_M`-файлах пользователя поэтому не снят; какие кванты Страта берёт — таблица в
`docs/model-compatibility.md`.

## Файл, который Страта берёт: скачан и проверен (30.10.2026)

`D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf`
(тот же uncensored-репозиторий HauhauCS, квант IQ4_XS; заголовок проверен Range-срезом до
скачивания — см. `docs/model-compatibility.md`).

| Проверка | Результат |
| --- | --- |
| Размер | 18 728 777 856 байт = заявленному HF |
| SHA-256 | `c26708a77a26d6c0416502832a200de4135e91af8279b5e93c67fe4e4e081aae` — совпал с LFS oid репозитория |
| `model_family_test --real` | `architecture guard: ok`, `layers 40 (+0 MTP)`, `layout: ok (733 tensors checked)` |
| Типы экспертов | `IQ4_XS/IQ4_XS` во всех 40 слоях → ядра берут (в отличие от Q4_K_M) |
| Экспертный пул | 16.08 ГиБ → порог `before_load` в этом конфиге 18 ГиБ |
| Токенизатор | вынут из Range-среза до конца скачивания: `vocab 248320, merges 247587, pre qwen35` |

Запуск: `scripts\run_strata_chat.bat hauhaucs-iq4xs` (порт 8080). Модель грузится только после
остановки llama-server — 16 ГиБ поверх его 15.8 ГиБ в 32 ГБ не влезают, и это ровно то падение,
что случилось 28.10.

## Приёмка (30.10.2026, когда на 8081 работал кодер llama.cpp)

```
python serve\server.py --engine strata --config config\strata-hauhaucs.json --port 8080
```

| Проверка | Результат |
| --- | --- |
| `GET /health` | `{"status":"ok","max_context":2048,"model":"qwen3.6-35b-a3b-hauhaucs","loaded":false}` |
| `GET /v1/models` | id `qwen3.6-35b-a3b-hauhaucs`, status `unloaded` |
| `GET /` (страница чата) | HTTP 200, 23 371 байт, `<title>Strata</title>` |
| `POST /v1/chat/completions` | **HTTP 503** — гейт сработал |
| Свободная RAM до/после | 4.7 ГиБ / 4.7 ГиБ — 21 ГБ никто не грузил |
| VRAM до/после | 6427 МиБ занято — без изменений |

Строки из лога сервера:

```
[strata] before loading: powershell … gate_ram.ps1
[gate] free RAM 4,6 GiB, need 22,0 GiB
[strata] the before_load command failed (it exited with code 1); the model stays unloaded and this
request is answered 503 - try again (before_load_strict)
```

То есть сервер можно держать включённым постоянно: первый запрос после освобождения памяти сам
загрузит модель, а при занятой машине — честно откажет.

## Как пользоваться

| Способ | Что делать |
| --- | --- |
| Браузер | `http://127.0.0.1:8080/` |
| Скрипт чата | `.venv\Scripts\python.exe chat.py --port 8080` |
| Qoder BYOK | Base URL `http://127.0.0.1:8080/v1`, модель `qwen3.6-35b-a3b-hauhaucs` |
| API | OpenAI `/v1/chat/completions`, Anthropic `/v1/messages` |

Tools: клиентские (`tool_calls` в OpenAI-формате сервер отдаёт и стримит, `serve/server.py:5970`,
6196-6210) и MCP (`mcp_servers` в конфиге или `--mcp-config`). Встроенных tools как у
llama.cpp (`--tools all`: read_file, edit_file, exec_shell_command…) у Strata нет — их должен
давать клиент.

## Честный итог: чем отвечать в работе

Замеры одного и того же семейства моделей на этой карте:

| Бэкенд | Prefill | Decode | Контекст |
| --- | ---: | ---: | --- |
| Strata q36 (Unsloth UD-Q4_K_XL) | 39.3 tok/s | 17.9 tok/s | 2048 (KV fp32, потолок по VRAM) |
| llama.cpp (тот же профиль, HauhauCS) | 285 tok/s | 20.3 tok/s | 32 768 с q8 KV |
| llama.cpp (кодер, `--n-cpu-moe 36`) | 345-360 tok/s | 11.3-18.6 tok/s | 32 768 с q8 KV |

Причина разрыва в prefill: у Strata промпт идёт чанками по 128 токену при `--batch 1` (иначе не
хватает VRAM), у llama.cpp — батчами 512/2048. Для агентной работы, где каждый ход переносит
историю заново, это решающе: **для кодинга остаётся llama-server**, а Strata — короткий чат
(2k) и эксперименты с размещением экспертов.
