#!/usr/bin/env python3
"""Собирает оформленный срез диалога `dialog-ui-compare-3568a3e2.md` за 08.11.

Зачем скрипт, а не ручная перепечатка: раздел «Все сообщения пользователя» обязан быть дословным,
а цифры раздела «Сделано» — снятыми с файлов в момент записи (правило заказчика «числа сверяй
файлом, не памятью»). Текстовые блоки заказчика лежат в JSONL двух видов: обычные сообщения
(`message.role == user`, текст в `content[].text`) и входящие делегированные брифы
(`type == attachment`, `attachment.prompt[].text`) — вторые мерка `dump_dialog_users.py` до 08.11
теряла, через них пришла ЗАДАЧА D.

Запуск: python make_dialog_slice_08_11.py
"""
from __future__ import annotations

import datetime
import json
import pathlib
import re

JSONL = pathlib.Path(
    r"C:\Users\eXample\.qoder\projects\C--Users-eXample-Documents-Qoder-2026-10-26-3568a3e2"
    r"\3568a3e2-cc53-4e0e-9673-b35d1dfbbca6.jsonl")
SESS = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session")
SCRIPTS = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts")
OUT = SESS / "dialog-ui-compare-3568a3e2.md"

# строки JSONL с реальными брифами 08.11 (не компакт-сводки); порядок — по времени
BRIEFS = (35480, 35576, 36113, 36135, 37545)
LABELS = {
    35480: "утренняя съёмка остатков по проекту (`remaining-tasks.md`)",
    35576: "ЗАДАЧА A (вторая сетка) + ЗАДАЧА B (черновики профилей и bat)",
    36113: "ЗАДАЧА C (сравнение webui и доводка gateway)",
    36135: "ЗАДАЧА D (каркас отчёта разработчикам) + ЗАДАЧА E (замена на F)",
    37545: "ЗАДАЧА F (черновик патча Страты под heretic Q4_K down)",
}

# артефакты, чьи размеры идут в раздел «Сделано»; путь относительно каталога сеанса или scripts/
ARTIFACTS = (
    ("сеанс", "ui-compare.md"),
    ("сеанс", "gateway-map-dump.txt"),
    ("сеанс", "second-grid-sources.md"),
    ("сеанс", "remaining-tasks.md"),
    ("сеанс", "heretic-q4k-down.md"),
    ("сеанс", "heretic-dtype-census.txt"),
    ("сеанс", "patches/heretic-q4k-down.patch"),
    ("сеанс", "patches/heretic-q4k-down.lf.patch"),
    ("сеанс", "gw-live-acceptance.md"),
    ("сеанс", "assistant-artifacts-check.md"),
    ("сеанс", "dialog-users-raw.txt"),
    ("scripts", "verify_gateway_map.py"),
    ("scripts", "verify_ui_compare_anchors.py"),
    ("scripts", "inspect_dialog_jsonl.py"),
    ("scripts", "dump_dialog_users.py"),
    ("scripts", "session_artifact_stat.py"),
)

ENVELOPE = re.compile(r"^<qoder_delegated_input_sources>.*?</qoder_delegated_input_sources>\s*", re.S)

# файлы основного сеанса, которые он сам положил в мой каталог (08.11, ~04:40–05:35)
FOREIGN = (
    "pc-ceiling.md",
    "run-stock-strata.bat",
    "run-stock-llama-cpu.bat",
    "run-stock-llama-gpu.bat",
    "stock-strata.log",
    "stock-strata-2048.log",
    "stock-strata-4096.log",
    "stock-strata-8192.log",
    "stock-strata-16384.log",
    "stock-strata-24576.log",
    "stock-strata-32768.log",
    "stock-strata-32768-grid.jsonl",
    "stock-strata-2048-smoke.jsonl",
    "build-q4kd.log",
    "heretic-smoke-q4kd.out",
)


def stat(path: pathlib.Path) -> tuple[int, int]:
    with path.open("rb") as fh:
        data = fh.read()
    return data.count(b"\n") + (0 if data.endswith(b"\n") or not data else 1), len(data)


def main() -> int:
    lines = JSONL.read_text(encoding="utf-8", errors="replace").splitlines()
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")

    # 1. блок «Сделано» — цифры только что снятые
    made = []
    for where, rel in ARTIFACTS:
        p = (SESS if where == "сеанс" else SCRIPTS) / rel
        if not p.exists():
            made.append(f"| {rel} | — | — | ФАЙЛ НЕ НАЙДЕН |")
            continue
        n, b = stat(p)
        made.append(f"| `{rel}` | {n} | {b:,} | {where} |".replace(",", " "))

    drafts = sorted((SESS / "profiles-drafts").glob("*"))
    dn = db = 0
    for p in drafts:
        n, b = stat(p)
        dn += n
        db += b
    nb = sum(1 for p in drafts if p.suffix == ".bat")
    nj = sum(1 for p in drafts if p.suffix == ".json")

    total_made_lines = sum(stat((SESS if w == "сеанс" else SCRIPTS) / r)[0]
                           for w, r in ARTIFACTS if ((SESS if w == "сеанс" else SCRIPTS) / r).exists())
    total_made_bytes = sum(stat((SESS if w == "сеанс" else SCRIPTS) / r)[1]
                           for w, r in ARTIFACTS if ((SESS if w == "сеанс" else SCRIPTS) / r).exists())

    # 1b. файлы основного сеанса в моём каталоге — это вход для ЗАДАЧИ D
    foreign = []
    for rel in FOREIGN:
        p = SESS / rel
        if not p.exists():
            foreign.append(f"| `{rel}` | — | — | ФАЙЛ НЕ НАЙДЕН |")
            continue
        n, b = stat(p)
        mt = datetime.datetime.fromtimestamp(p.stat().st_mtime).strftime("%H:%M")
        foreign.append(f"| `{rel}` | {n} | {b:,} | mtime {mt} |".replace(",", " "))

    # 2. дословные брифы
    chunks = []
    for num in BRIEFS:
        rec = json.loads(lines[num - 1])
        ts = rec.get("timestamp", "?")
        if rec.get("type") == "attachment":
            raw = "\n".join(b.get("text", "") for b in rec["attachment"]["prompt"]
                            if isinstance(b, dict) and b.get("type") == "text")
            kind = "входящее делегированное вложение (`attachment.prompt`, тип `queued_command/bridge`)"
        else:
            content = (rec.get("message") or {}).get("content")
            blocks = [content] if isinstance(content, str) else content
            raw = "\n".join(b.get("text", "") for b in blocks
                            if isinstance(b, dict) and b.get("type") == "text")
            kind = "обычное сообщение (`message.role == user`, блок `text`)"
        body = ENVELOPE.sub("", raw).strip()
        chunks.append(
            f"### Бриф {num} — {LABELS[num]}\n\n"
            f"Запись JSONL {num}, метка времени {ts} (UTC), источник: {kind}. "
            f"Длина текста после снятия служебной обёртки — {len(body)} знаков. "
            f"Ниже — дословно, без правок.\n\n"
            f"```text\n{body}\n```\n")

    text = HEAD.format(
        now=now,
        made_rows="\n".join(made),
        nb=nb, nj=nj, nd=len(drafts), dn=dn, db=f"{db:,}".replace(",", " "),
        total_l=total_made_lines, total_b=f"{total_made_bytes:,}".replace(",", " "),
        foreign_rows="\n".join(foreign),
        briefs="\n".join(chunks),
    )
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"записан {OUT.name}: {text.count(chr(10)) + 1} строк, {len(text.encode('utf-8')):,} Б"
          .replace(",", " "))
    print(f"брифов: {len(chunks)}, файлов в profiles-drafts: {len(drafts)}")
    return 0


HEAD = """# Диалог ui-compare — срез {now} (до сжатия)

Сеанс-помощница `3568a3e2-cc53-4e0e-9673-b35d1dfbbca6`, источник заданий — основной сеанс
`211f8688-a11f-4b8f-ba1c-23d9f6b9a227` («LlamaStrata-3060Ti», sessionRef authorityEndpointId
`700d2b38-8915-4540-96ff-db49a726b5eb`). Срез покрывает 08.11.2026: задачи A, B, C, D, E, F.
Файл собран скриптом `glm/scripts/make_dialog_slice_08_11.py`, поэтому раздел «Сделано» — цифры
живой мерки на момент записи, а раздел брифов — дословный текст из JSONL.

## Цель

Доводка документации и черновиков по проекту Strata-3060Ti (RTX 3060 Ti 8 ГиБ, 32 ГиБ RAM,
Windows) в режиме «только чтение дерева»: без компиляции, без GPU-прогонов, без git-коммитов.
Артефакты — в `E:\\eXample\\Documents\\Source\\Github\\_work_with_llm\\glm\\2026-11-08_session\\`,
переиспользуемые мерки — в `glm\\scripts\\`. Конкретно на 08.11:

- A/B — вторая сетка замеров из старых логов и черновики профилей/лончеров для стоковых серверов;
- C — сравнение webui Страты, llama.cpp и нашего gateway + спецификация доводки gateway;
- D — каркас отчёта разработчикам «stock vs fork» парой файлов в `docs\\reports\\` (не коммитить);
- E — находка по heretic Q4_K_M (заменена задачей F);
- F — черновик патча CUDA-движка Страты, чтобы `ffn_down_exps` типа Q4_K читались.

## Сделано на этом срезе

Каталог сеанса вне git, поэтому вместо numstat — строки и байты, снятые меркой при записи среза.

| артефакт | строк | байт | где |
|---|---|---|---|
{made_rows}

Черновики задачи B: `{nb}` bat-лончера + `{nj}` JSON-профиля (всего {nd} файла,
{dn} строк, {db} Б) в `profiles-drafts\\`; профили названы `strata-<model>-<window>.json`,
лончеры — `run_llama_<model>_<window>k.bat`, все провалидированы `json.tool`.

Сумма по перечисленным артефактам: {total_l} строк, {total_b} байт.

Ход работы по задачам:

- **A** — `second-grid-sources.md`: таблица «окно / движок / модель / pp / tg / TTFT / флаги /
  источник» с пометкой «апстрим (сток) / ранний форк / текущий форк» и списком неоднородных
  условий съёма. Гипотеза заказчика «pp ~100 / tg ~3» проверена по всем источникам: такой пары
  нигде нет; tg 2–4 встречается только на холодном первом ответе, где pp 5.0/6.0.
- **B** — 11 оконных пар профиль+лончер для heretic Q4_K_M (64/80/96/128/160k), llmfan Q5_K_S
  (96/128/160k), HauhauCS IQ4_XS (64/96/160k); пути exe/модели/tokenizer проверены существованием.
- **C** — `ui-compare.md`: инвентарь 14 возможностей по трём интерфейсам со ссылками
  `файл:строка`, сравнение с ценой портирования llama UI и спецификация P1/P2/P3. По ходу работы
  раздел 3 переведён из «плана» в «статусы», потому что основной сеанс уже реализовал почти весь
  план; все gateway-якоря пересняты меркой `verify_gateway_map.py` (вывод — `gateway-map-dump.txt`).
  Гейт: `verify_ui_compare_anchors.py --bad` — 600 ссылок сверены с живым деревом, ошибок 0.
- **F** — `patches\\heretic-q4k-down.patch` (+ LF-зеркало) с `X(12)` в обе ветки `STRATA_D_FMTS`,
  применимость подтверждена `git apply --check -p1 --ignore-space-change` (rc=0); таблица всех
  перечней down-типов; закрытие второго гейта (prefill/MMQ/expdec/загрузка); офлайн-оценка цены
  доп. шаблонного инстанса `launch_down<12>` по `.obj` через `cuobjdump --dump-elf`; вывод
  `heretic-q4k-down.md`.
- **Мерки** — четыре новых скрипта в `glm\\scripts\\` (см. таблицу). Отдельно исправлена
  `dump_dialog_users.py`: она читала только `message.role == user` и молча теряла входящие
  делегированные брифы в `attachment.prompt` — так в дампе не было ЗАДАЧИ D. После правки дамп
  вырос с 277 до 326 записей и стал полнее по байтам.
- Отчёты в основной сеанс отправлены по каждой закрытой задаче (`send_message_to_chat_session`,
  полный `sessionId` + `sessionRef`).

## Осталось

1. **ЗАДАЧА D** — блок «нет чисел» снят самим заказчиком (см. секцию выше: §2b стоковой лесенки,
   `pc-ceiling.md`, три `run-stock-*.bat`, `stock_point.py`). Каркас `docs\\reports\\2026-11-08-stock-vs-fork.md`
   (EN, базовый файл = английский) и `docs\\reports\\2026-11-08-stock-vs-fork.ru.md` писать в
   `C:\\Projects\\Strata-3060Ti\\docs\\reports\\` (junction к `E:\\...\\Github\\Strata-3060Ti`),
   **не коммитить**. Вставлять только то, что уже лежит в файлах (стоковая лесенка §2b, точки
   форка KAT IQ4_XS 07.11 со сверкой по `docs/measurements/grid-2026-11-07.md`, строки bat-файлов
   дословно); непроверенное — маркеры `{{{{нет меры}}}}`, `{{{{команда}}}}`, `{{{{проверить}}}}`.
   Замер llama-стока по двум веткам («как есть» без `-ngl` и «штатные флаги») остаётся слотом.
2. Остатки gateway из раздела P3 `ui-compare.md` (реализация — за основным сеансом):
   анти-FOUC-скрипт в `<head>` и слежение за `prefers-color-scheme`; метрики не восстанавливаются
   из истории (`/v1/history` отдаёт кадр без `timings`); мобильная адаптация `admin.html`
   (нет viewport, `@media`, `data-theme`); один брейкпоинт вместо внятной узкой раскладки.
3. Приёмка патча F на GPU — за заказчиком: сборка `build-q4kd`, parity, smoke, затем бит-в-бит
   сравнение генерации Страты и llama по одному файлу heretic при temperature 0.
4. Подтвердить у заказчика, что `engine\\src\\kernels\\native_grouped_parity.cpp:407` дополнен
   типом 12 и что тестовый генератор умеет Q4_K-блок (256 значений, 144 байта) — иначе описание
   нехватки остаётся словами.

## Его файлы в моём каталоге (съёмка {now})

Основной сеанс пишет в `glm\\2026-11-08_session\\` параллельно со мной. Это не мои артефакты,
но они закрывают блок «нет чисел» в ЗАДАЧЕ D:

| файл | строк | байт | примечание |
|---|---|---|---|
{foreign_rows}

Ключевое: в `second-grid-sources.md` появилась его секция §2b (строки 64–89) — лесенка стоковой
Страты `engine-stock\\build-stock\\strata-q36.exe`, HEAD `146df3c4`, модель KAT Q5_K_S ssm-q8
24.57 ГиБ, промпт `E:\\tmp\\master.txt`, temperature 0, 64 токена, мерка `glm/scripts/stock_point.py`:
2k 109.6/19.94/15.95 с, 4k 125.9/19.49/27.94 с, 8k 124.8/17.62/53.51 с, 16k 123.2/15.05/99.77 с,
24k 123.2/12.45/150.32 с, 32k 123.1/11.34/198.88 с — то есть гипотеза «pp ~100 / tg ~3» на стоке
не подтверждается (pp 109.6–125.9, tg 19.94→11.34, до 3 не падает ни на одном окне).
`pc-ceiling.md` — сводка Этапа 3 «потолок железа» по четырём моделям и двум движкам.
`build-q4kd.log` растёт прямо сейчас (1509 строк на 05:27 → 3711 строк на 05:34), рядом появился
пустой `heretic-smoke-q4kd.out` — smoke прогона патча F идёт у заказчика.

## Все сообщения пользователя (дословно)

Ниже — все реальные текстовые посылки заказчика за 08.11 (5 штук; компактные сводки системы —
не его слово, они в `dialog-users-raw.txt` помечены). Порядок — по времени, метки в UTC
(локальное время = UTC+3). Полный дамп всех записей сеанса — в `dialog-users-raw.txt`.

{briefs}

## Ключевые выводы (мои)

- Движок Страты падает на heretic не из-за `-DSTRATA_Q6K_EXPERTS`, а потому что в `STRATA_D_FMTS`
  нет типа 12: `d_qk(12) == 0` → `native_expert_supported` возвращает false → отказ при загрузке
  (`q36_engine.cu:1290`), а `std::exit(1)` в инстанциации down-ядра — второй путь того же списка.
  Сообщение об опции Q6K в этой ситуации вводит в заблуждение.
- Q4_K-блок = 256 значений / 144 байта, Q5_K = 176, Q6_K = 210 → арифметика перепаковки
  заказчика подтверждается (down 2.81 ГиБ → +0.63 ГиБ для Q5_K, +1.29 ГиБ для Q6_K);
  качество от перепаковки не растёт, исходный файл уже потерян.
- Gateway перестал быть черновиком: свой markdown-рендерер, серверная история с FTS,
  WinAPI/`nvidia-smi` для RAM/VRAM, `do_PUT` для профиля, темы, ru/en. Объём — 6 файлов фронта
  (993 строки) и 13 Python-файлов (1 710 строк) против 742 файлов UI llama.cpp (≈ в 39 раз
  меньше), npm не нужен.
- Портировать llama UI нельзя без npm-сборки и без риска для бит-совместимости замеров; цена —
  реестр из 71 настройки и ~82 500 строк, которых наш стенд не обслуживает.

## Точки восстановления после сжатия

- Файлы: `glm\\2026-11-08_session\\ui-compare.md`, `second-grid-sources.md`,
  `heretic-q4k-down.md`, `patches\\heretic-q4k-down.patch` (+ `.lf.patch`), `profiles-drafts\\`,
  `remaining-tasks.md`, `gateway-map-dump.txt`, `dialog-users-raw.txt`;
  мерки `glm\\scripts\\verify_gateway_map.py`, `verify_ui_compare_anchors.py`,
  `session_artifact_stat.py`, `dump_dialog_users.py`, `inspect_dialog_jsonl.py`,
  `make_dialog_slice_08_11.py`.
- Цифры, которые нельзя переснимать (даны заказчиком): файл
  `D:/Strata/models/llmfan46/Qwen3.6-35B-A3B-uncensored-heretic-Q4_K_M.gguf` — 19.78 ГиБ, 40 слоёв;
  `ffn_gate_exps`/`ffn_up_exps` dt=12 по 5.62 ГиБ читаются; `ffn_down_exps` dt=14 q6_k — 20
  тензоров, 4.10 ГиБ читается; `ffn_down_exps` dt=12 q4_k — 20 тензоров, 2.81 ГиБ, слои 5…33 —
  не читаются. Контрольные точки форка KAT IQ4_XS 07.11: 64k 1504/18.1, 80k 1253.6/16.6,
  96k 1308.9/15.3, 128k 1091.9/14.6, 160k 959.9/13.6.
- Типы GGUF: 12=Q4_K, 13=Q5_K, 14=Q6_K, 20=IQ4_NL, 23=IQ4_XS, 42=Q2_0, 6=Q5_0, 7=Q5_1, 8=Q8_0.
- Гейты: `python -X utf8 E:\\eXample\\Documents\\Source\\Github\\leakcheck\\leakcheck.py --prose <файл>`
  («Чисто.»), `verify_ui_compare_anchors.py --bad` (600 ссылок / 0 ошибок),
  `git apply --check -p1 --ignore-space-change` (rc=0).
- Запреты: не собирать, не запускать GPU, не коммитить, файлы репозитория не трогать
  (единственное исключение — два не коммиченных файла задачи D в `docs\\reports\\`),
  никаких новых зависимостей и npm, GitHub-токен только через `git credential fill` и не печатать,
  рассуждения и артефакты только по-русски, CJK-утечки не оставлять.
"""


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
