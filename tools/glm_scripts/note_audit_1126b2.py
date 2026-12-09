#!/usr/bin/env python3
# Точечные вставки итога аудита в summary цикла и в проектную память, с проверкой уникальности якоря.
import io, subprocess, sys, os

PAIRS = [
    (
        "E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-26_session/summary_wave-371b2.md",
        "## Не проверено (фаза B)",
        """### Аудит резолва и носителей форковых фич (23:23–23:28, тот же финал `d908397347`)

Снята отдельным носителем (`glm/scripts/audit_merge_resolution_1126b2.sh`,
`audit_fork_features_1126b2.sh`, `audit_fork_carriers_1126b2.sh`, `audit_anchor_count_1126b2.sh`,
`audit_resolution_area_1126b2.sh`), вывод дописан в `measure_final_series_1126b2tip6.txt`:

- шесть снятых апстримом флагов — 0 упоминаний в `app/src`, `app/test`, `script`; четыре живых —
  1/6/2/2; `package.json:30` содержит `--max_old_space_size=8192`, все восемь форковых скриптов —
  по одному вхождению;
- `checkout.ts` — 2 × `--end-of-options` и три якоря (`:113`, `:122`, `:174`), `clone.ts` — один
  якорь `cloningRepository.cloningInto` и импорт `t` (`:13`); `trampoline-askpass-handler.ts` —
  0 вставок при 11 удалениях, и в diff виден снятый блок авто-доверия отпечатку `github.com`
  (`SHA256:nThbg6…`), остаточных упоминаний host key в `app/src/lib/trampoline` — 0;
- площадь РЕЗОЛВА (файлы, отличающиеся от обоих родителей мержа) — ровно 4 пути: `app-store.ts`,
  `checkout.ts`, `clone.ts`, `package.json`; наш дифф против апстрима даёт в них 15/18, 4/3, 2/1,
  8/0 — то есть в резолве сохранено только наше, ручных слияний не было;
- носители четырёх форковых фич, названных в плане, живут ВНЕ площади резолва — пересечение меркой
  `comm -12` по обоим родителям даёт 0 из 8 путей: формат дат —
  `app/src/lib/l10n/date-locale.ts` (вызовы `app/src/lib/format-date.ts:46`,
  `app/src/models/formatting-preferences.ts:214`), посекундный тик —
  `app/src/main-process/update-download-monitor.ts:110` (файла в апстримной базе нет), форковые
  release notes — `app/src/lib/release-notes.ts:132` через форковый `app/src/lib/fork-changelog.ts`,
  `noteExternalCheck()` — определение `app/src/ui/lib/update-store.ts:119` и вызов
  `app/src/ui/app.tsx:773`. Форковых файлов, добавленных поверх апстрима в `app/src`, — 30.

Найдено при этом две собственные ошибки меры, обе исправлены в том же журнале:

1. «`app-store.ts` — 71 вызов `t(`» — артефакт ПОДСТРОЧНОГО `grep`: те же 71 дают `emit(`, `get(`,
   `commit(`. Мерка с границей слова даёт 13 якорей в HEAD, и ровно 13 добавляет наш diff против
   апстрима, тогда как в апстримной базе подстрочно 58, а с границей слова — 0. Сканер
   `fork_merge_anchor_scan_2026-11-22.py` считает корректно (`(?<![A-Za-z0-9_$.])t\\('`), поэтому его
   «17 → 17» подстрочным артефактом не испорчено. Ложная цифра не успела попасть ни в один
   git-носитель, ни в тело PR, ни в память (мерка по четырём файлам — 0 совпадений); она жила только
   в плане и в ad-hoc блоке журнала.
2. Первая версия пересечения («носителей, затронутых резолвом: 8») взяла неверную базу —
   `git diff --name-only e58953b6e8 15cb66e584` это весь форковый дифф против апстрима, а не площадь
   резолва. Корректная мерка — `comm -12` диффов от ОБОИХ родителей, она даёт 4 файла и 0 пересечений.

""",
    ),
    (
        "C:/Users/eXample/.qoder/projects/E--eXample-Documents-Source-Github-Fork-github-desktop-bahooo/memory/project-merge-371-state.md",
        "## Открыто",
        """- МЕРКА ЯКОРЕЙ ОБЯЗАНА ГРАНИЧИТЬ ИМЯ, А НЕ ИСКАТЬ ПОДСТРОКУ. `grep -o "t(' "` ловит `emit(`,
  `get(`, `commit(`: по `app-store.ts` подстрочная мера даёт 71, из них 58 — в апстримной базе,
  настоящих якорей 13 (граница слова `[^A-Za-z0-9_]t\\('`), и ровно 13 добавляет наш diff против
  апстрима. `fork_merge_anchor_scan` корректен (`(?<![A-Za-z0-9_$.])t\\('`), его числа не пострадали;
  ложная 71 осталась только в плане и в ad-hoc блоке журнала, в git-носители не уехала (мерка по
  четырём файлам — 0 совпадений).
- ПЛОЩАДЬ РЕЗОЛВА МЕРИТЬ ОТ ОБОИХ РОДИТЕЛЕЙ. `git diff --name-only <апстрим> <мерж>` — это весь
  форковый дифф (сотни путей), пересечение с ним даёт ложные «8 носителей в площади». Правильно
  `comm -12` диффов от базы форка и от апстрима: 4 файла (`app-store.ts`, `checkout.ts`, `clone.ts`,
  `package.json`) с нашим содержимым 15/18, 4/3, 2/1, 8/0 — ручных слияний нет.
- НОСИТЕЛИ ФОРКОВЫХ ФИЧ ВНЕ ПЛОЩАДИ РЕЗОЛВА (доказано 26.11, пересечение 0 из 8): формат дат —
  `app/src/lib/l10n/date-locale.ts` (вызовы `format-date.ts:46`, `formatting-preferences.ts:214`),
  посекундный тик — `app/src/main-process/update-download-monitor.ts:110` (в апстриме файла нет),
  форковые release notes — `release-notes.ts:132` + форковый `fork-changelog.ts`,
  `noteExternalCheck()` — `ui/lib/update-store.ts:119` и вызов `ui/app.tsx:773`; форковых файлов в
  `app/src` — 30. Шесть снятых флагов 0, `--end-of-options` в `checkout.ts` 2, якоря 3 и 1, импорт
  `t` в `clone.ts:13`, trampoline −11/0 вставок и 0 остаточных упоминаний host key.

"""),
]

for path, anchor, addition in PAIRS:
    with io.open(path, encoding="utf-8") as fh:
        text = fh.read()
    n = text.count(anchor)
    if n != 1:
        print("BAD anchor count %d!=1 in %s" % (n, os.path.basename(path)))
        continue
    if addition.strip().splitlines()[0][:40] in text:
        print("SKIP already inserted in %s" % os.path.basename(path))
        continue
    text = text.replace(anchor, addition + anchor, 1)
    with io.open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    print("OK inserted into %s (%d bytes)" % (os.path.basename(path), len(text)))
