#!/bin/bash
# Меры автоматики docs/inbox_autopilot.py: selftest, инвентарь, план «было -> станет».
# Логи — в каталог сеанса; код возврата снимается сразу после команды, не из пайпа.
set -u
DOCS="C:/Projects/Strata-3060Ti"
SCRIPTS="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session"
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
cd "$DOCS" || exit 2

echo "=== 1. --selftest (ждём все зелёные, rc=0) ==="
python docs/inbox_autopilot.py --selftest
echo "rc(selftest)=$?"

echo
echo "=== 2. --scan: инвентарь inbox ==="
python docs/inbox_autopilot.py --scan
echo "rc(scan)=$?"

echo
echo "=== 3. побайтовый слепок дерева docs до плана ==="
# Прежняя мера `git status --porcelain -- docs` была бутафорией: в корне C:/Projects/Strata-3060Ti
# репозитория нет, git печатал fatal, оба файла слепка оставались пустыми и `diff -q` двух пустых
# файлов всегда выдавал «OK». Теперь меряется само дерево: sha1 каждого файла.
python "$SCRIPTS/docs_snapshot_2026-11-11.py" make "$OUT/docs-snapshot-before-plan.json"
echo "rc(snapshot-make)=$?"

echo
echo "=== 4. --classify --plan: таблица раскладки, запись запрещена ==="
python docs/inbox_autopilot.py --classify --plan
echo "rc(plan)=$?"

echo
echo "=== 5. слепок после плана: расхождений быть не должно ==="
python "$SCRIPTS/docs_snapshot_2026-11-11.py" cmp "$OUT/docs-snapshot-before-plan.json"
echo "rc(plan-did-not-write)=$?"
