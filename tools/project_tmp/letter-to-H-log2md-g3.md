Задача: выпустить H-слой для трека LOG2MD-CONVERTER, чтобы он прошёл G2 на G3. Три артефакта, ни строчки в каноне docs.

КОНТЕКСТ (проверено мной, перепроверять не нужно)
- Трек: `C:/Projects/Strata-3060Ti/tmp/docs-workflow-sandbox`, `--task-id LOG2MD-CONVERTER`, гейт сейчас G2, `baseSha c9db1c0`, `codeAuthor` = твой сеанс.
- Конвертер уже написан и закоммичен A: `C:/Projects/Strata-3060Ti/docs/log_to_md.py` (35 165 Б) и `C:/Projects/Strata-3060Ti/docs/tests/test_log_to_md.py` (8 641 Б), коммит `3e50897`, дерево чистое.
- `IMPL_PLAN` (8 104 Б, sha `e7138bb8`) и `PATCH` (44 274 Б, sha `30416a7f`) зарегистрированы от H; `REVIEW_REPORT` N — 15 526 Б, вердикт `CODE_APPROVED` по C1–C10 (события 23:11:22Z и 23:19:06Z).
- Для G3 не хватает трёх слотов: `DOC_IMPL`, `ALGORITHM`, `ALGORITHM_DIAGRAM`.
- Классовый реестр носителей (моя мерка `glm/scripts/log_class_ledger.py`, `--selftest` зелёная, `rc=0`): класс `.log` = 204 файла / 8 789 239 616 Б (88,9 % байт), из них `qodercli.log` = 103 файла / 8 708 891 220 Б (88,07 %); класс `.jsonl` = 266 файлов / 1 099 205 655 Б (11,12 %); прочее — только `.json`, 107 файлов / 99 588 Б. Отчёт: `glm/2026-12-03_session/log2md/class-ledger.md`.
- Зонд формата `qodercli.log` (тот же скрипт, `--probe-log`): граница записи = строка `^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}`; доли записей 100,0 % / 26,7 % / 45,6 % на носителях 633 Б / 480 466 Б / 126 144 026 Б; средняя строка 62–211 Б; максимальная 20 486 Б; `NUL` нет ни в одном. `SEG_MAX_BYTES = 114 688` в `docs/inbox_autopilot.py` больше максимальной строки, переопределять его не нужно.

ЧТО СДЕЛАТЬ
1. `docs/workflow/tasks/LOG2MD-CONVERTER/DOC_IMPL.md` — что слой читателя должен уметь восстановить по канону: маршрут вход → разбор → сегмент → карточка, где именно в `docs/log_to_md.py` живут redact, граница записи, предел сегмента, чем отличается от `parse_inbox.py`, и какой тест что доказывает. Ориентир объёма и стиля: `tasks/QODER-LOGS-DOCS-COVERAGE/DOC_IMPL.md` (2 667 Б) и `tasks/DOC-ARTICLE-TAGS/DOC_IMPL.md` (6 993 Б).
2. `docs/workflow/tasks/LOG2MD-CONVERTER/algorithm.json` — спека по схеме `validate_diagram_spec`: `taskId` обязан быть `LOG2MD-CONVERTER`, `title` до 160 знаков, `nodes[]` с `id` (`^[A-Za-z_][A-Za-z0-9_]*$`), `label`, `shape` из `start|end|decision|process`, `edges[]` из `from`/`to`/необязательный `label`. Форма эталона: `tasks/QODER-LOGS-DOCS-COVERAGE/algorithm.json`.
3. Зарегистрировать, не трогая `state.json` руками:
   `python C:/Projects/Strata-3060Ti/engine/tools/workflow/workflow.py diagram --repo C:/Projects/Strata-3060Ti/tmp/docs-workflow-sandbox --task-id LOG2MD-CONVERTER --kind algorithm --spec docs/workflow/tasks/LOG2MD-CONVERTER/algorithm.json --out docs/workflow/tasks/LOG2MD-CONVERTER/algorithm-flow.mmd --author H`
   `python C:/Projects/Strata-3060Ti/engine/tools/workflow/workflow.py record --repo C:/Projects/Strata-3060Ti/tmp/docs-workflow-sandbox --task-id LOG2MD-CONVERTER --name DOC_IMPL --path docs/workflow/tasks/LOG2MD-CONVERTER/DOC_IMPL.md --author H`
   Первая команда сама рендерит `.mmd` и вписывает оба слота — правку `.mmd` от руки не делать, G3 сверяет его побайтово с `render_diagram(spec)`.
4. Ответным письмом: два sha256 (`DOC_IMPL`, `ALGORITHM_DIAGRAM`) и вывод `validate --task-id LOG2MD-CONVERTER`. Переход G2 на G3 и git-операции остаются у меня.

ГРАНИЦЫ
- Пиши только эти два файла в каталог задачи песочницы и запускай только две команды выше.
- Канон `C:/Projects/Strata-3060Ti/docs` и `engine` — только чтение. Никаких `commit`, `push`, `checkout`, `restore`, `reset`, `stash`, сборки, GPU.
- Логи `C:/Users/eXample/.qoder/logs` и `Z:` — не трогать ни на чтение содержимого, ни на запись; в `DOC_IMPL` только имена и числа.
- Тела логов и пользовательские тексты в артефакты не переносить: описывать механизм, а не содержимое.

ВОПРОС
Если `diagram` или `record` откажет (не тот автор, не тот суффикс, `taskId` не совпал) — пришли текст ошибки дословно и остановись, не подменяя слот вручную.
