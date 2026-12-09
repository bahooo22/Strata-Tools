# -*- coding: utf-8 -*-
"""Дополнение A к слоту IMPL_PLAN трека LOG-DISTILL-94: валидатор формы + выход (3b).

Идемпотентность: при наличии заголовка раздела 12 повторный запуск ничего не пишет.
Вызов: python -X utf8 append_impl_plan_A.py [--apply]
"""
import argparse
import hashlib
import pathlib

TARGET = pathlib.Path("C:/Projects/Strata-3060Ti/tmp/docs-workflow-sandbox/docs/workflow/tasks/LOG-DISTILL-94/IMPL_PLAN.md")
PLAN = pathlib.Path("C:/Users/eXample/.qoder/plans/steady-river-mink.md")
HEAD = "## 12. Дополнение A от 04.12: требование валидатора формы и принятый выход по осям"

BLOCK = """

## 12. Дополнение A от 04.12: требование валидатора формы и принятый выход по осям

Раздел добавлен A (ведение реестра); текст H выше не переписывается. Основание: N показала, что требование
«валидатор формы в `--check`» жило только в плане (`steady-river-mink.md:76`), а в этом слоте слов
`валидатор` и `cmd_check` до правки не было ни одного (снимок до: 49 984 Б / sha256 `13ae4d42a7e1`).

1. **Валидатор формы карточки обязателен в `cmd_check`** (`docs/distill_jsonl.py:1328-1401`). Мерка краснеет
   на: карточке без одного из четырёх блоков `Идея` / `Алгоритм` / `Реализация` / `Чем закончилось`; на блоке
   `Алгоритм`, `Реализация` или `Чем закончилось` без хотя бы одного числа; на заголовке-счётчике (перечень
   инструментов вместо предметного названия); на карточке тяжелее 12 288 Б; на карточке без единственной
   справочной строки `Доказательная строка`. Мерка пропускает ручной пересказ и пересказ по сигналу 5
   (`basis: model-read`): отсутствие детерминированного источника прозы ошибкой не является, ошибкой является
   пустой блок.
2. **Принятый выход по осям — (3b)**: `llama-cpp` и `gpu-unlock` заводятся `pathPrefixes` + `categoryOrder`
   без `keywords`, плюс приоритет каталожного префикса `process/<id>/` в `classify()`
   (`docs/projects.js:93-115`) до сравнения очков. Цифры съёмки на каноне `30b54c7`: 0 переходов среди 1233
   существующих записей, 190 из 190 и 20 из 20 кандидатов получают свою ось; с `keywords` — те же 190 и 20,
   но 5 лишних переходов уже принятым статьям; без приоритета — 15 и 4, а ничьи решаются позицией в массиве.
   Носители: `plan94_axis_margin_measure.js` (N, sha256 `54e58281e481`, мой прогон побайтовом равен её
   `n94_ack3_margin.json`) и `tmp/plan94-n/axis/plan94_axis_prefix_priority_measure.js` (A, sha256
   `17007b4ad8c9`).
3. Правка `classify()` идёт следующим узким `PATCH` после приёмки пилота формы хозяином; раунд 19 остаётся
   про форму, и перенос в канон и коммит до этого показа заморожены.
"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    pb = PLAN.read_bytes()
    pl = pb.decode("utf-8").split("\n")
    print("план: %d Б / sha256 %s / строк %d" % (len(pb), hashlib.sha256(pb).hexdigest()[:12], len(pl)))
    print("якорь :76 содержит 'Раунд 19 обязан закрыть': %s" % ("Раунд 19 обязан закрыть" in pl[75]))
    raw = TARGET.read_bytes()
    text = raw.decode("utf-8")
    print("до: %d Б / sha256 %s / CR %d / строк %d"
          % (len(raw), hashlib.sha256(raw).hexdigest()[:12], raw.count(b"\r"), len(text.split("\n"))))
    if HEAD in text:
        print("идемпотентно: раздел 12 уже есть, запись не требуется")
        return 0
    out = text.rstrip("\n") + "\n" + BLOCK
    nb = out.encode("utf-8")
    print("после: %d Б / sha256 %s / CR %d / строк %d / дельта %+d"
          % (len(nb), hashlib.sha256(nb).hexdigest()[:12], nb.count(b"\r"), len(out.split("\n")), len(nb) - len(raw)))
    if not args.apply:
        print("--check: запись не выполнена")
        return 0
    TARGET.write_bytes(nb)
    back = TARGET.read_bytes()
    print("записано: побайтовом равно %s" % (back == nb))
    return 0 if back == nb else 1


if __name__ == "__main__":
    raise SystemExit(main())
