#!/usr/bin/env bash
# 1) Дописать в журнал опроверг подстрочной мерки и носители форковых фич с проверкой
#    пересечения с площадью резолва. 2) Найти, куда «71 якорь» успела попасть в носителях.
set -u
REPO="E:/eXample/Documents/Source/Github/Fork/github_desktop_bahooo"
GLM="E:/eXample/Documents/Source/Github/_work_with_llm/glm"
S="$GLM/2026-11-26_session"
LOG="$S/measure_final_series_1126b2tip6.txt"
cd "$REPO" || exit 3

{
  echo "### носители форковых фич и опроверг подстрочной мерки $(date -Iseconds) ###"
  echo 'ОПРОВЕРГ: «app-store.ts: 71 вызов t(» — артефакт подстроки.'
  echo '  подстрочно 71 = 58 вхождений в АПСТРИМНОЙ базе (emit/get/commit) + 13 наших;'
  echo '  мерка с границей слова: 13 якорей в HEAD, наш дифф против апстрима добавляет 13,'
  echo '  апстримная база с границей слова: 0. То есть все наши якори на месте.'
  echo '  ПаттерН носителя fork_merge_anchor_scan корректен: lookbehind (?<![A-Za-z0-9_$.]),'
  echo '  поэтому его числа (17 -> 17 ВХОЖДЕНИЙ по площади) подстрочным артефактом не испорчены.'
  echo '--- носители форковых фич и их строки ---'
  echo 'формат дат:'
  echo '  app/src/lib/l10n/date-locale.ts (форковый файл): $(test -f app/src/lib/l10n/date-locale.ts && echo есть)'
  grep -n 'getDateFnsLocale' app/src/lib/format-date.ts app/src/models/formatting-preferences.ts | sed 's/^/  /'
  echo 'посекундный тик:'
  grep -n 'setInterval' app/src/main-process/update-download-monitor.ts | sed 's/^/  /'
  echo "  файла в апстримной базе нет: $(git cat-file -e e58953b6e8:app/src/main-process/update-download-monitor.ts 2>/dev/null && echo ЕСТЬ || echo нет)"
  echo 'форковые release notes:'
  grep -n 'getForkReleaseSummaries' app/src/lib/release-notes.ts | sed 's/^/  /'
  echo 'noteExternalCheck:'
  git grep -n 'noteExternalCheck' -- app/src | sed 's/^/  /'
  echo '--- пересечение носителей с площадью резолва (должно быть пусто) ---'
  AREA=$(git diff --name-only e58953b6e8 15cb66e584 | tr '\n' ' ')
  echo "площадь мержа относительно апстрима: $AREA"
  HIT=0
  for c in app/src/lib/l10n/date-locale.ts app/src/main-process/update-download-monitor.ts \
           app/src/lib/release-notes.ts app/src/lib/fork-changelog.ts \
           app/src/ui/lib/update-store.ts app/src/ui/app.tsx app/src/lib/format-date.ts \
           app/src/models/formatting-preferences.ts; do
    case " $AREA " in *" $c "*) echo "  ВНУТРИ ПЛОЩАДИ: $c"; HIT=$((HIT + 1));; esac
  done
  echo "  носителей, затронутых резолвом: $HIT"
  echo "форковых файлов, добавленных поверх апстрима: $(git diff --name-only --diff-filter=A e58953b6e8 HEAD -- app/src | wc -l)"
  echo "porcelain=$(git status --porcelain | wc -l)"
} >> "$LOG" 2>&1
{
  echo '--- поиск подстрочной цифры в носителях ---'
  for f in "$S/pr-body-upstream-sync-1126.md" "$S/summary_wave-371b2.md" \
           "$REPO/docs/fork-localization-progress.md" \
           "C:/Users/eXample/.qoder/projects/E--eXample-Documents-Source-Github-Fork-github-desktop-bahooo/memory/project-merge-371-state.md"; do
    n=$(grep -c '71 якор\|71 вызов\|якоря 71\|71 `t(' "$f" 2>/dev/null)
    echo "$(basename "$f"): совпадений «71 якорь/вызов» = ${n:-нет-файла}"
  done
} >> "$LOG" 2>&1
tail -34 "$LOG"
