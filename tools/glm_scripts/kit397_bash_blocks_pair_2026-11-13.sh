#!/usr/bin/env bash
# Пара мерок синтаксиса bash-блоков kit-release.yml: рабочее дерево (ожидаем rc=0)
# копия из git HEAD с дефектом (фигурная скобка вместо fi) - ожидаем rc=1, саботаж-контроль жив.
# Код возврата снимается до tail: из пайпа rc принадлежит хвосту.
set -u
cd /c/Projects/Strata-3060Ti/engine || exit 2
MEASURE="/e/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/ci_bash_blocks_syntax.py"
OLD=/e/tmp/kit_wf_head_bash.yml

git show HEAD:.github/workflows/kit-release.yml > "$OLD" 2>/dev/null || exit 2

echo "== рабочий файл дерева =="
python -X utf8 "$MEASURE" .github/workflows/kit-release.yml > /tmp/wf-work.out 2>&1; rc_work=$?
echo "rc(work)=$rc_work"; cat /tmp/wf-work.out; echo

echo "== копия из git HEAD (саботаж-контроль) =="
python -X utf8 "$MEASURE" "$OLD" > /tmp/wf-head.out 2>&1; rc_head=$?
echo "rc(head)=$rc_head"; cat /tmp/wf-head.out; echo

if [ "$rc_work" -eq 0 ] && [ "$rc_head" -eq 1 ]; then
  echo "ГЕЙТ Bash-БЛОКОВ OK: рабочий зелёный, HEAD с фигурной скобкой краснеет"
  exit 0
fi
echo "ГЕЙТ Bash-БЛОКОВ НЕ ПРОЙДЕН: rc(work)=$rc_work rc(head)=$rc_head"
exit 1
