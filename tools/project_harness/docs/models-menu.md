# Как выбирать модель и настройки

## Что вообще подходит

| Движок | Архитектура | Дополнительные требования |
| --- | --- | --- |
| llama.cpp | любая GGUF | ничего сверх памяти |
| Страта (`q36`) | только `qwen35moe` | dense-тензоры (ssm_alpha/beta, нормы) — F32/BF16/F16/Q8_0/IQ4_XS; эксперты gate/up и down — из списков `STRATA_GU_FMTS`/`STRATA_D_FMTS` |

Поэтому «любая красивая модель» работает в llama.cpp и может не работать в Страте. Пред-проверка без
скачивания:

```bat
.venv\Scripts\python.exe glm\scripts\hf_header_probe.py <repo_id> <filename>
```

Зонд качает первые 96 МиБ (Range) и печатает архитектуру, MTP-блок, пары квантов экспертов и вердикт
Страты по слоям.

## Проверенные файлы (31.10.2026)

| Файл | Размер | Страта | llama.cpp |
| --- | ---: | --- | --- |
| `katcoder\…i1-IQ4_XS` | 17.86 ГиБ | да (MTP, ssm Q8_0) | да |
| `llmfan46\…heretic-Q4_K_M` | 19.8 ГиБ | нет: down `Q4_K` в 20/40 | да |
| `llmfan46\…-heretic-Q4_K_M` | 19.8 ГиБ | нет: down `Q4_K` в 20/40 | да |
| `Huihui\…-Coder-30B-Q4_K_M` | 17.3 ГиБ | нет: `qwen3moe`, другой family | да |
| `llmfan46\…Q5_K_S` (не скачан) | 22.91 ГиБ | да: эксперты `Q5_K`, ssm `Q8_0`, MTP | да |
| `llmfan46\…Q5_K_M` (не скачан) | 23.64 ГиБ | да: `Q5_K`/`Q6_K`, ssm `Q8_0`, MTP | да |
| **`unsloth\…UD-Q5_K_S` (не скачан)** | **23.78 ГиБ** | **да: `Q5_K`/`Q6_K`, ssm принимается, MTP** | да |
| `unsloth\…UD-Q5_K_M` (не скачан) | 25.23 ГиБ | да, MTP | да |
| `Huihui\…Q5_K` (не скачан) | 23.61 ГиБ | нет: ssm_alpha/beta `Q5_K` | да |
| `LuffyTheFox\…APEX-Mini` (не скачан) | 18.83 ГиБ | нет: down `Q4_K` | да |

Gated без токена HF (HTTP 401): официальный `Qwen/Qwen3.6-35B-A3B-GGUF` и
`HauhauCS/…-MTP-GGUF`. Полный скан 31.10 — `glm\2026-10-31_session\hf-model-scan.md`.

## Бесцензурные кодерные — только llama.cpp

Скан 31.10 (131 файл, запросы `uncensored coder`, `abliterated coder`, `heretic coder`) не нашёл ни
одной бесцензурной кодерной модели, которую берёт Страта: все либо другой архитектуры
(`qwen3moe`, `qwen2`, `llama`, `qwen35`), либо с квантованными плотными тензорами
(`KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED` — `ssm_alpha` в Q5_K). Для llama.cpp годятся:

- `Huihui-Qwen3-Coder-30B-A3B-Instruct-abliterated` Q5_K_S/Q5_K_M (19.63/20.23 ГиБ) — локально уже есть Q4_K_M;
- `Qwen3-Coder-30B-A3B-Instruct-Heretic` Q5_K_S/Q5_K_M (19.63/20.23 ГиБ);
- `Qwen2.5-Coder-32B-Instruct-abliterated`/`Uncensored` Q5_K_S/Q5_K_M (21.08/21.66 ГиБ);
- `IQuest-Coder-V1-40B-Thinking-heretic` Q5_K_S (25.53 ГиБ).

### Найдено позже: кодер для ОБОИХ движков

01.11.2026 проверен заголовком `KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf`
(`mradermacher/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED-i1-GGUF`, 17.86 ГиБ):
`qwen35moe`, MTP-блок есть, эксперты `IQ4_XS/IQ4_XS`, плотные тензоры все принимаются — Страта берёт
все 41 слой. Это единственный найденный кодер с MTP и без цензуры, пригодный обоим движкам.

- ссылка: `https://huggingface.co/mradermacher/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED-i1-GGUF/resolve/main/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf`
- SHA-256: `3db4507e8c2336e5444dbdb56da7fed45a7597f10c0f53299b998d1f5bba280a`
- Q5-версия той же модели (22.88 ГиБ) имеет `ssm` в Q5_K — её можно запустить в Страте после
  перепаковки `ssm_alpha/beta` в Q8_0 (`glm/scripts/repack_ssm_q8.py`, 60 тензоров; результат на D:,
  проверен заголовком). Но Q5 в Страте медленнее IQ4_XS (16k: 30.4 против 38.2; 48k: 28.2 против 35.3),
  поэтому для Страты рабочим остаётся IQ4_XS.

## Сравнение с ik_llama.cpp

Собран `ik_llama.cpp` (30.10.2026, там есть `build_qwen35moe` и MTP). На IQ4_XS он **медленнее**
mainline: tg 29.1-30.3 против 31.25, pp 162-188 против 491. `-rtr` даёт +1.2 tok/s, но разрыв не
закрывает; при большой доле CPU (`ncmoe 36`) — 23.77 против 23.45. Вывод: для нашей модели и железа
остаёмся на mainline; их кванты (`IQ4_K`) не проверялись.

## Меню настроек

Всё живёт в `gateway/config.json` и в аргументах бэкендов:

| Что | Где | Значение по умолчанию |
| --- | --- | --- |
| порт входа | `gateway/config.json` → `port` | 8080 |
| модель по умолчанию на бэкенд | `backends.<имя>.model` | `qwen3.6-35b-a3b-heretic` / `…-iq4xs` |
| окно бэкенда | `backends.<имя>.n_ctx` | 48000 (llama), 16384 (Страта) |
| порог границы | `compact_boundary_at` | `85` (`90:95` — диапазон) |
| чекпойнты | `checkpoint_at` | `[20, 45, 70]` |
| сжатие дампов | `headroom` | `false` |
| модель Страты | `scripts\run_strata_chat.bat <slug>` | `config\strata-<slug>.json` |
| окно/резерв Страты | `scripts\bench_window.bat <ctx> <reserve> <mmq>` | 2048 / 768 / 1 |

Выбор сервера в чате — это выбор модели: суффикс `-llama` или `-strata` в имени.

## Что выбрать под задачу

- **Длинный агентный диалог** — llama.cpp, окно 32-48k, KV `q4_0/q4_0`, `--n-cpu-moe 32` для Q5,
  `--spec-draft-n-max 8` при MTP-файле (см. `docs/llamacpp-tuning.md`, `docs/mtp-vs-not.md`).
- **Чат/кодер с быстрым ответом** — Страта на KAT IQ4_XS, окно 16k-48k, `--kv-type q4_0`,
  `--mtp 2 --draft-vocab 8192` (16k — 42.1 tok/s, 48k — 38.9).
- **Без цензуры и с MTP-блоком** — `katcoder …i1-IQ4_XS` (оба движка), `llmfan46 …Native-MTP Q5_K_S`
  (llama.cpp; в Страте медленнее IQ4_XS).
- **Q5/точность** — только llama.cpp (`ncmoe 32`, `-ctk/-ctv q8_0`, `--spec-draft-n-max 8`).
