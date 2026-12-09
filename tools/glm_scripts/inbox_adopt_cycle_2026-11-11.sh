#!/usr/bin/env bash
# Цикл приёмки записи (§2.5, шаг f): предпросмотр -> запись N сегментов -> идемпотентность ->
# откат со сверкой побайтового слепка дерева docs.
# Режимы: rehearsal — репетиция с откатом (ничего не остаётся); keep — та же запись, но файлы
# остаются в дереве (чтобы смотреть глазами); full — полный прогон без `--limit` и без отката.
# Вызов: bash inbox_adopt_cycle_2026-11-11.sh <rehearsal|keep|full> [число сегментов]
set -u
MODE="${1:-rehearsal}"
LIMIT="${2:-10}"
DOCS="C:/Projects/Strata-3060Ti"
SCRIPTS="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session"
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
cd "$DOCS" || exit 2
AUTO="docs/inbox_autopilot.py"
SNAP="$SCRIPTS/docs_snapshot_2026-11-11.py"
SNAPFILE="$OUT/docs-snapshot-$MODE.json"
LOG="$OUT/adopt-$MODE.log"

echo "=== 0. состояние реестра до записи (--scan) ==="
python $AUTO --scan
echo "rc(scan)=$?"

echo
echo "=== 1. предпросмотр: --dry-run --limit $LIMIT (ни одного файла) ==="
python $AUTO --classify --plan --limit "$LIMIT"
echo "rc(plan-limit)=$?"

python "$SNAP" make "$SNAPFILE"
echo "rc(snapshot-make)=$?"
if [ "$MODE" = "rehearsal" ]; then
  echo
  echo "=== 2. --dry-run: запись запрещена, дерево не тронуто ==="
  python $AUTO --dry-run --limit "$LIMIT"
  echo "rc(dry-run)=$?"
  python "$SNAP" cmp "$SNAPFILE" --quiet
  echo "rc(dry-run-clean)=$? (ждём 0: dry-run обязан не создавать файлов)"
fi

echo
echo "=== 3. запись: --adopt --limit $LIMIT ==="
python $AUTO --adopt --limit "$LIMIT" > "$LOG" 2>&1
rc=$?
cat "$LOG"
echo "rc(adopt)=$rc"
RUN=$(grep -oE 'прогон [0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}' "$LOG" | head -1 | cut -d' ' -f2)
echo "run_id=$RUN"
WROTE=$(grep -oE 'записано [0-9]+' "$LOG" | head -1 | cut -d' ' -f2)
echo "записано_файлов=$WROTE"

echo
echo "=== 4. что появилось в дереве ==="
if [ -f "$SNAPFILE" ]; then
  python "$SNAP" cmp "$SNAPFILE"
  echo "rc(after-adopt)=$? (ждём 1: расхождение = ровно записанные документы)"
else
  echo "слепок не снимался (режим $MODE): расхождение дерева здесь не меряется"
fi

echo
echo "=== 5. идемпотентность: тот же прогон ещё раз (ждём записано 0) ==="
python $AUTO --adopt --limit "$LIMIT" > "$OUT/adopt-$MODE-second.log" 2>&1
rc2=$?
grep -E 'прогон|записано|осиротевших' "$OUT/adopt-$MODE-second.log"
echo "rc(adopt-second)=$rc2"
WROTE2=$(grep -oE 'записано [0-9]+' "$OUT/adopt-$MODE-second.log" | head -1 | cut -d' ' -f2)
echo "записано_второй_прогон=$WROTE2 (ждём 0)"

if [ "$MODE" = "rehearsal" ]; then
  echo
  echo "=== 6. откат: --undo $RUN и сверка слепка ==="
  python $AUTO --undo "$RUN"
  echo "rc(undo)=$?"
  python "$SNAP" cmp "$SNAPFILE"
  echo "rc(undo-restored)=$? (ждём 0: дерево побайтово как до записи)"
fi
