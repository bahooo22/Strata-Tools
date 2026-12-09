#!/usr/bin/env bash
# Финальная приёмка серии мержа на HEAD: все хостовые меры одним прогоном.
# Ничего не правит, только меряет; журналом пользуются тело коммита и дневник.
# Базы и имя журнала берутся из окружения, чтобы один и тот же носитель служил
# нескольким сериям: BASE_MERGE — коммит ДО мержа этой серии, TAG — суффикс журнала.
set -u
REPO="E:/eXample/Documents/Source/Github/Fork/github_desktop_bahooo"
GLM="E:/eXample/Documents/Source/Github/_work_with_llm/glm"
TAG="${TAG:-1126}"
LOG="$GLM/2026-11-26_session/measure_final_series_${TAG}.txt"
export ELECTRON_RUN_AS_NODE=1
# Без этого python печатает кириллицу в cp1251, а чтение git-объектов внутри мер
# молча недосчитывает файлы (замер 26.11).
export PYTHONUTF8=1
export PYTHONIOENCODING=utf-8
QODER="/f/Program Files/Qoder/Qoder.exe"
BASE_MERGE="${BASE_MERGE:-14ebafd5b3}"
DRIFT_BASE="${DRIFT_BASE:-2970f9ae1f}"
DRIFT_NEW="${DRIFT_NEW:-7d306ba78c}"

cd "$REPO" || exit 3

run() {
  echo "--- $* ---"
  "$@" 2>&1
  echo "rc=$?"
}

{
  echo "### снято $(date -Iseconds) на HEAD $(git rev-parse --short HEAD) ###"

  echo '--- маркеры конфликта в дереве ---'
  git grep -c '^<<<<<<<' -- app script docs README.md 2>/dev/null
  echo "rc=$? (1 = не найдено, это нужный ответ)"

  run "$QODER" script/i18n-freshness.mjs --parity
  run "$QODER" script/i18n-freshness.mjs --audit
  run "$QODER" script/i18n-freshness.mjs --upstream upstream/development
  run "$QODER" script/i18n-freshness.mjs --untranslated

  run python "$GLM/scripts/ready_group_gap_2026-11-22.py" --gate \
    --catalogs app/locales/la.json,app/locales/eo.json,app/locales/tlh.json,app/locales/qya.json

  run python "$GLM/scripts/fork_merge_anchor_scan_2026-11-22.py" \
    --base "$BASE_MERGE" --head HEAD

  echo '--- drift (база/новый апстрима, площадь от базы мержа до HEAD) ---'
  DRIFT_BASE="$DRIFT_BASE" DRIFT_NEW="$DRIFT_NEW" DRIFT_PREV="$BASE_MERGE" DRIFT_OURS=HEAD \
    python "$GLM/scripts/en_value_drift_gate_2026-11-26.py"
  echo "rc=$?"

  echo '--- цитаты файл:NNN в документах ---'
  run python "$GLM/scripts/doc_line_refs_scan_2026-11-22.py" --selftest
  run python "$GLM/scripts/doc_line_refs_scan_2026-11-22.py" --all-docs --root .

  echo '--- prettier по отслеживаемым файлам (git ls-files) ---'
  # Полный glob ('./**/*.{ts,json…}') на хосте захватывает игнорируемый Git
  # каталог Python/ в дереве и краснеет на чужих файлах, поэтому список берётся
  # из git ls-files — так же, как в CI, где незакоммиченного каталога нет.
  git ls-files -z '*.ts' '*.tsx' '*.js' '*.jsx' '*.json' '*.scss' '*.html' \
    '*.yaml' '*.yml' '*.mjs' \
    | xargs -0 -n 200 "$QODER" node_modules/prettier/bin-prettier.js \
        --config .prettierrc.yml --check 2>&1 | tail -6
  echo "prettier rc=${PIPESTATUS[1]} (1 = есть расхождения)"

  echo '--- markdownlint: документы форка ---'
  "$QODER" node_modules/markdownlint-cli/markdownlint.js README.md docs/fork-*.md \
    --config .markdownlint.js --rules .markdownlint-rules.js 2>&1 | tail -6
  echo "rc=${PIPESTATUS[0]}"

  echo '--- markdownlint: все отслеживаемые md (базовая линия — красна по замыслу) ---'
  git ls-files -z '*.md' | xargs -0 "$QODER" node_modules/markdownlint-cli/markdownlint.js \
    --config .markdownlint.js --rules .markdownlint-rules.js 2>&1 | wc -l
  echo "строк замечаний выше; rc=${PIPESTATUS[1]}"

  echo '--- состояние дерева ---'
  git status --porcelain
  echo "porcelain строк: $(git status --porcelain | wc -l)"
  echo '--- серия ---'
  git log --oneline "$BASE_MERGE..HEAD"
  echo "коммитов в серии: $(git rev-list --count "$BASE_MERGE..HEAD")"
} > "$LOG" 2>&1
echo "журнал: $LOG"
tail -8 "$LOG"
