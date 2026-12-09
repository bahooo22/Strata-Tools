#!/usr/bin/env bash
# Гейты раунда r48 (docs, форма В5 + транши имён). Один проход: пересъёмка производных
# носителей, затем восемь машинных гейтов.
#
# Код возврата снимается ИЗ ПРЯМОГО вызова, а не из пайпа: в `cmd | tail` переменная `?`
# принадлежит tail и печатала бы нули вместо красных гейтов (урок 14.11, повторялся дважды).
# Вызов: bash gates-r48.sh [LOG]
set -u
DOCS="C:/Projects/Strata-3060Ti/docs"
LOG="${1:-E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-06_session/plan94-r48/gates-r48c.txt}"
OUT="E:/tmp/r48-step.txt"
mkdir -p "$(dirname "$LOG")" E:/tmp
cd "$DOCS" || exit 9

run() {  # run <метка> <число строк хвоста> <команда...>
  local label="$1" n="$2"; shift 2
  echo "### $label" | tee -a "$LOG"
  "$@" > "$OUT" 2>&1
  local rc=$?
  tail -n "$n" "$OUT" | tee -a "$LOG"
  echo "rc($label)=$rc" | tee -a "$LOG"
  return 0
}

rung() {  # rung <метка> <греп-паттерн> <команда...> - для гейтов с многотысячным выводом
  local label="$1" pat="$2"; shift 2
  echo "### $label" | tee -a "$LOG"
  "$@" > "$OUT" 2>&1
  local rc=$?
  grep -E "$pat" "$OUT" | head -8 | tee -a "$LOG"
  echo "rc($label)=$rc" | tee -a "$LOG"
  return 0
}

: > "$LOG"
# Порядок не переставить: `tag_migrate --write` читает корпус из `data.js`, а `build_manifest`
# читает теги из `article-tags.json`. После переименования файлов первый проход даёт реестр по
# устаревшему каталогу, поэтому нужен build -> tag-write -> build, иначе 40 новых путей
# оказываются «нет в реестре и нет в exempt».
run build-pre 3 python -X utf8 build_manifest.py
run tag-write 4 python -X utf8 tag_migrate.py --write
run build 6 python -X utf8 build_manifest.py
# `--check` сверяет `data.js` с тем, что даёт диск, а живые журналы растут между шагами: в
# r48c разрыв вышел 1480 байт за 78 секунд pytest. Поэтому сверка - сразу за сборкой.
rung tags-check "TAGS OK|FP OK|FAIL|расхожд" python -X utf8 tag_migrate.py --check
run check 5 python -X utf8 build_manifest.py --check
run budget 6 python -X utf8 build_manifest.py --check-budget
run privacy 6 python -X utf8 build_manifest.py --privacy
rung links "ПРОВЕРКА ССЫЛОК|цели ссылок|РАЗРЫВ КАНОНА" python -X utf8 distill_jsonl.py --check-links
run selftest 3 python -X utf8 distill_jsonl.py --selftest
run pytest-r48 6 python -X utf8 -m pytest tests/test_r48_preview.py -s -q -p no:cacheprovider
run pytest-full 4 python -X utf8 -m pytest tests -s -q -p no:cacheprovider
echo "### status" | tee -a "$LOG"
git status --short | tee -a "$LOG"
echo "### numstat" | tee -a "$LOG"
git diff --numstat | tee -a "$LOG"
echo "лог: $LOG"
