# Что взять с 5080 обратно и какие команды там гонять

Первичник: `glm\2026-11-16_session\kit572-5080-bundle-acceptance-2026-11-16.md` (приёмка бандла,
все цифры), `glm\2026-11-16_session\kit572-5080-run1-partial.md` (цифры до обрыва, в профиль не едут).

## 1. Обратно нужен ОДИН носитель

`kit-probe-<дата>-<имя-машины>.zip` — он пишется на уровень ВЫШЕ `-OutDir`, путь печатается
строкой `бандл:`. Внутри уже всё: 12 JSON/JSONL из корня `-OutDir`, все `logs\*.log`, каталог
`smoke-bench.json\` и `MANIFEST.json` с sha256 каждого файла. Отдельные логи не присылать.

Приёмка на этой машине: распаковать в рабочий каталог и прогнать
`python -X utf8 C:\Users\eXample\.qoder\skills\strata-foreign-hardware-tuning\scripts\read_bundle.py <каталог>`
→ rc=0 «снято», rc=1 «находка» (цифры читаемы), rc=2 «мера не состоялась» (без `MANIFEST.json`).

## 2. Куда зонд что кладёт

| носитель | место |
| --- | --- |
| `hardware.json` `model.json` `recommend.json` `plan.json` `ceiling.jsonl` `top.jsonl` `variants.jsonl` `variants-summary.json` `variants-verdict.json` `verdict.txt` `llama-top.json` `smoke.json` `index.json` `MANIFEST.json` | корень `-OutDir` |
| логи ног: `strata-<метка>-w<окно>-a<att>-r<reserve>-n<super>-mtp<mtp>-p<повтор>.log`, `llama-*`, `smoke-server.log` / `.err.log` | `-OutDir\logs\` |
| вывод инлайн-suites `results.json`, `progress.json` | каталог `-OutDir\smoke-bench.json\` (CLI `bench run --out` пишет директорию, не файл) |
| архив бандла | на уровень ВЫШЕ `-OutDir` |

## 3. Команды (D:\llm_kit, D:\llm_model, `-OutDir D:\kit-probe-2`)

Полный съём (Страта + llama + smoke + упаковка):

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File D:\llm_kit\kit572_foreign_ceiling_probe_2026-11-14.ps1 -KitDir D:\llm_kit -Gguf D:\llm_model\Qwen3.6-35B-A3B-uncensored-heretic-Q8_0.gguf -All -OutDir D:\kit-probe-2
```

Только переупаковка уже снятого (движок не поднимается, секунды) — этим закрылся прогон 16.11:

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File D:\llm_kit\kit572_foreign_ceiling_probe_2026-11-14.ps1 -KitDir D:\llm_kit -Gguf D:\llm_model\Qwen3.6-35B-A3B-uncensored-heretic-Q8_0.gguf -Bundle -OutDir D:\kit-probe-2
```

Снять план ног без запуска движка (состав ступеней попадает в `plan.json`, приёмка перестанет
писать «состав ног неизвестен»):

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File D:\llm_kit\kit572_foreign_ceiling_probe_2026-11-14.ps1 -KitDir D:\llm_kit -Gguf D:\llm_model\Qwen3.6-35B-A3B-uncensored-heretic-Q8_0.gguf -Plan -OutDir D:\kit-probe-2
```

Самотест зонда на этом железе (ничего не меряет):

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File D:\llm_kit\kit572_foreign_ceiling_probe_2026-11-14.ps1 -SelfTest
```

## 4. Осталось незакрытым после принятого бандла

1. **llama-нога**: `top_window=0`, `rc=4 load-failed`, `load_s=5.5` — по коду цикла (`:814-822`)
   это момент, когда `llama-server` сам завершился, а не таймаут. Причина в бандле не читаема:
   err-лог (416 Б) обрывается на `load_model`, stdout пуст, **код выхода зонд не пишет**.
   Дозамер: `-Engine llama -Llama` (или `-All`) + рядом в PowerShell `$p.ExitCode`; точную argv
   ноги воспроизводить руками НЕ надо — её отдаёт комплект (`recommend.py --engine llama`).
2. **Строка запуска llama для Шага 5**: в `recommend.json` лежит только ветка `engine=strata`,
   а Шаг 5 требует `launch` для обоих движков. Снимается без движка (десятки секунд на вызов):
   `kit\runtime\python\python.exe kit\recommend.py --config hardware.json --gguf <gguf> --engine llama --window 163840 --json > llama-launch.json`
   (из рабочего каталога комплекта; `--engine` обязателен, иначе auto-цикл падает rc=2).
3. **Шум базиса**: разброс двух повторов базиса 42.2 % стал порогом, поэтому все четыре ручки
   `decision=noise`. Чтобы отличить «рычаг» от «шума» — ≥3 повтора на ногу (`-Passes 3`).
4. **Редакция зонда на машине** — прежняя 139 134 Б / `773f4cb217c235bf`; актуальная (с починкой
   свёртки кодов) 143 578 Б / `99c4fcee2327964d`, в переносе `kit572-transfer-2026-11-16.zip`
   (16 133 427 Б, sha256 `1b20ffd75b30f15a`). Для новых прогонов брать её, иначе MANIFEST
   снова зафиксирует старую.
5. **Правки в зонде, отложенные до следующей редакции** (чтобы не плодить подпись посреди
   полевого прогона): `index.json` пишется до `-Bundle` и вечно даёт `MANIFEST.json: NOT
   MEASURED`; `smoke-bench.json` как каталог даёт `bytes: 1` и ложковую note у приёмки; `/props`
   читается по именам `n_ctx`/`max_context`/`model_name` и на чужой сборке вернул null;
   `Invoke-LlamaLeg` не сохраняет код выхода.
