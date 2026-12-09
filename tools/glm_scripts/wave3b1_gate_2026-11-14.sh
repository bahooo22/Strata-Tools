#!/usr/bin/env bash
# Гейт волны 3b1: машинные строки git и progress выходят из меры аудита
# через построчную аннотацию l10n-ignore.
#
# Каждый вызов пишет лог в $LOG/<имя>.log и печатает rc СРАЗУ за командой —
# иначе код возврата принадлежит последней команде пайпа, а не проверяемой.
#
# Прогон: bash /opt/glm-scripts/wave3b1_gate_2026-11-14.sh [каталог_логов]
set -u
cd /work || exit 2

LOG=${1:-/tmp/gate_wave3b1}
mkdir -p "$LOG"

PROG='app/src/lib/progress/checkout.ts app/src/lib/progress/clone.ts
app/src/lib/progress/fetch.ts app/src/lib/progress/pull.ts
app/src/lib/progress/push.ts'
GIT='app/src/lib/git/description.ts app/src/lib/git/merge.ts
app/src/lib/git/stash.ts app/src/lib/git/assisted-commit/snapshot.ts'
FILES=$(printf '%s\n' $PROG $GIT | tr '\n' ' ')

gate() {
  local name=$1
  shift
  "$@" >"$LOG/$name.log" 2>&1
  local rc=$?
  echo "$name rc=$rc"
  return $rc
}

gate prettier-write npx prettier --write $FILES
gate prettier-check npx prettier --check $FILES
gate tsc ./node_modules/.bin/tsc --noEmit -p tsconfig.json
gate eslint npx eslint --rulesdir ./eslint-rules $FILES
gate audit npm run l10n:audit
gate parity npm run l10n:parity

echo '--- ключевые строки ---'
grep -Eo 'visible literals: [0-9]+[^|]*\| uncovered: [0-9]+' "$LOG/audit.log" 2>/dev/null
grep -Eo 'leaf keys[^,]*|issues: [0-9]+' "$LOG/parity.log" 2>/dev/null
echo "находок в девяти размеченных файлах: $(
  grep -cE 'lib/(progress/(checkout|clone|fetch|pull|push)|git/(description|merge|stash|assisted-commit/snapshot))\.ts' \
    "$LOG/audit.log" 2>/dev/null
)"
echo "аннотаций в этих файлах: $(grep -h 'l10n-ignore' $FILES | wc -l)"
echo "logs: $LOG"
