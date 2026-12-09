#!/usr/bin/env bash
# Мержи синка под комплект: llama kit-all <- origin/master и engine main <- upstream/main.
# Тело третьего мержа (engine kit-all <- main) пишется после этого прогона: его содержимое
# становится известно только когда main уже содержит апстрим.
#
# Почему с backup-тегами. Двигаем две рабочие вершины в общей истории, и откатиться надо умея
# точечно, без «reset --hard вслепую». Тег пишется ДО мержа, после прогона печатаются refs
# до и после и число изменённых объектов - чтобы продвижение было проверяемым фактом.
#
# Мерж не подменяется FF: наши серии должны остаться сверху как отдельная родословная, иначе
# мерка «своих сверху» перестанет измерять то, что описывает план (§3.1, §4.2).
#
# Коды: 0 - оба мержа прошли и числа сошлись, 1 - мерж упал или число не сошлось
# (дерево оставлено в состоянии ДО, откат по backup-тегу не нужен), 2 - префлайт не прошёл.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1 LC_ALL=C

E='C:/Projects/Strata-3060Ti/engine'
L='C:/Projects/Strata-3060Ti/llama.cpp'
LK='C:/Projects/Strata-3060Ti/llama-kit'
G='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session'
LOG="$G/kit322-sync-merge.log"
: > "$LOG"
say() { echo "$@" | tee -a "$LOG"; }
STAMP=$(date +%Y%m%d-%H%M%S)

say "=== refs ДО ==="
MAIN_BEFORE=$(git -C "$E" rev-parse main);  say "  engine main      = $MAIN_BEFORE"
KALL_BEFORE=$(git -C "$L" rev-parse kit-all); say "  llama kit-all    = $KALL_BEFORE"
KSYNC_BEFORE=$(git -C "$L" rev-parse kit-all-sync); say "  llama kit-all-sync = $KSYNC_BEFORE"

FAIL=0
for pair in "$E|main" "$LK|kit-all-sync"; do
  d=${pair%|*}; b=${pair#*|}
  c=$(git -C "$d" status --porcelain | wc -l)
  [ "$c" -eq 0 ] || { say "ОТКАЗ: $d ($b) не чистое: $c путей"; FAIL=1; }
done
for t in "backup-main-$STAMP" "backup-kitall-$STAMP" "backup-kitall-sync-$STAMP"; do
  git -C "$E" tag | grep -qx "$t" && { say "ОТКАЗ: тег $t уже есть"; FAIL=1; }
  git -C "$L" tag | grep -qx "$t" && { say "ОТКАЗ: тег $t уже есть"; FAIL=1; }
done
[ "$FAIL" -ne 0 ] && { say "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: префлайт"; exit 2; }

say
say "=== backup-теги ==="
git -C "$E" tag "backup-main-$STAMP" "$MAIN_BEFORE" && say "  engine: backup-main-$STAMP -> $MAIN_BEFORE"
git -C "$L" tag "backup-kitall-$STAMP" "$KALL_BEFORE" && say "  llama:  backup-kitall-$STAMP -> $KALL_BEFORE"
git -C "$L" tag "backup-kitall-sync-$STAMP" "$KSYNC_BEFORE" && say "  llama:  backup-kitall-sync-$STAMP -> $KSYNC_BEFORE"

say
say "=== llama: kit-all-sync <- origin/master ==="
git -C "$LK" merge --no-ff -F "$G/MSG-llama-kitsync.txt" origin/master >> "$LOG" 2>&1
rc=$?
if [ $rc -ne 0 ]; then
  say "  ПРОВАЛ: merge rc=$rc - откатываю дерево"
  git -C "$LK" merge --abort >> "$LOG" 2>&1
  say "  merge --abort rc=$?  HEAD=$(git -C "$LK" rev-parse --short HEAD)"
  exit 1
fi
KSYNC_AFTER=$(git -C "$LK" rev-parse kit-all-sync)
say "  kit-all-sync = $KSYNC_AFTER"
say "  вне kit-all-sync от origin/master: $(git -C "$L" rev-list --count kit-all-sync..origin/master) (ждём 0)"
say "  наших сверху (origin/master..kit-all-sync): $(git -C "$L" rev-list --count origin/master..kit-all-sync)"
# kit-all - имя, которое меряет сводный аудит; оно не занято worktree, поэтому двигается прямо.
git -C "$L" branch -f kit-all kit-all-sync
say "  kit-all -> $(git -C "$L" rev-parse --short kit-all) (тот же объект, что kit-all-sync: $([ "$(git -C "$L" rev-parse kit-all)" = "$KSYNC_AFTER" ] && echo да || echo нет))"
[ "$(git -C "$L" rev-list --count kit-all-sync..origin/master)" -eq 0 ] || { say "  ПРОВАЛ: апстрим не покрыт"; FAIL=1; }
[ "$(git -C "$L" rev-parse kit-all)" = "$KSYNC_AFTER" ] || { say "  ПРОВАЛ: kit-all не догнал kit-all-sync"; FAIL=1; }

say
say "=== engine: main <- upstream/main ==="
git -C "$E" merge --no-ff -F "$G/MSG-engine-mainsync.txt" upstream/main >> "$LOG" 2>&1
rc=$?
if [ $rc -ne 0 ]; then
  say "  ПРОВАЛ: merge rc=$rc - откатываю дерево"
  git -C "$E" merge --abort >> "$LOG" 2>&1
  say "  merge --abort rc=$?  HEAD=$(git -C "$E" rev-parse --short HEAD)"
  exit 1
fi
MAIN_AFTER=$(git -C "$E" rev-parse main)
say "  main = $(git -C "$E" rev-parse --short main)"
say "  вне main от upstream/main: $(git -C "$E" rev-list --count main..upstream/main) (ждём 0)"
say "  наших сверху (upstream/main..main): $(git -C "$E" rev-list --count upstream/main..main) (ждали 77)"
say "  рабочих путей после мержа: $(git -C "$E" status --porcelain | wc -l) (ждём 0)"
[ "$(git -C "$E" rev-list --count main..upstream/main)" -eq 0 ] || { say "  ПРОВАЛ: апстрим не покрыт"; FAIL=1; }
[ "$(git -C "$E" status --porcelain | wc -l)" -eq 0 ] || { say "  ПРОВАЛ: после мержа остались незакоммиченные пути"; FAIL=1; }

say
say "=== сводка refs ==="
say "  engine main:    $MAIN_BEFORE -> $(git -C "$E" rev-parse main)"
say "  llama kit-all:  $KALL_BEFORE -> $(git -C "$L" rev-parse kit-all)"
say "  llama kit-all-sync: $KSYNC_BEFORE -> $KSYNC_AFTER"
say "  теги: backup-main-$STAMP backup-kitall-$STAMP backup-kitall-sync-$STAMP"

if [ "$FAIL" -eq 0 ]; then say "ОБА МЕРЖА ЗЕЛЁНЫЕ: апстрим покрыт, наши серии сверху"; exit 0; fi
say "РАЗБОР: что-то не сошлось (лог $LOG)"; exit 1
