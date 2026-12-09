#!/usr/bin/env bash
# sync1618_replay_kitsync_2026-11-16.sh — шаг 1 для llama: replay 21 коммита,
# мерж в kit-all-sync и в master.
#
# Отказ прежнего прогона (sync1617): 5a4afd807 стоит на shallow-граниче
# (.git/shallow), cherry-pick не видит родителя 6d3568e31 (#32296) и берёт пустое
# база-дерево — отсюда add/add на двух файлах. Лечение: до replay поднять глубину
# fetch --deepen 200, тогда окно = ровно 6d3568e31..origin/master, а у первого
# коммита появляется настоящий родитель.
#
# Коды выхода: 0 — replay с зелёным гейтом деревьев, оба мержа staged без конфликтов;
# 1 — конфликты в kit-all-sync или master (состояние сохранено) либо гейт не сошёлся;
# 2 — префлайт/PNS (ничего не тронуто или тронут только scratch-worktree).
set -u
LK=/c/Projects/Strata-3060Ti/llama-kit
LM="/e/eXample/Documents/Source/Github/Strata-3060Ti/llama-master"
RW=/e/tmp/sync1617-replay
SES="/e/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-16_session"
BASE=6d3568e31d4e4b1e4db4acb8f6ceaad0084932f3  # апстримный #32296, фактический родитель окна
say() { echo "$@"; }
FAIL=0

say "=== префлайт ==="
[ "$(git -C $LK rev-parse HEAD)" = "0f94ea77591898457db2eb703cb872dc3f8e23db" ] || { say "ОТКАЗ: kit-all-sync HEAD не 0f94ea775"; exit 2; }
[ "$(git -C $LK status --porcelain | wc -l)" -eq 0 ] || { say "ОТКАЗ: llama-kit грязно"; exit 2; }
[ "$(git -C "$LM" rev-parse HEAD)" = "ff9b2f619332f7787545658130b7d5c0d323168a" ] || { say "ОТКАЗ: llama-master HEAD не ff9b2f619"; exit 2; }
[ "$(git -C "$LM" status --porcelain | wc -l)" -eq 0 ] || { say "ОТКАЗ: llama-master грязно"; exit 2; }
[ -d "$RW/.git" ] || [ -f "$RW/.git" ] || { say "ОТКАЗ: scratch-worktree $RW не найден"; exit 2; }
git -C "$RW" cherry-pick --quit > /dev/null 2>&1
git -C "$RW" reset --hard sync1617-replay > /e/tmp/sync1618-reset.out 2>&1; rc=$?
[ $rc -eq 0 ] || { say "ОТКАЗ: reset scratch rc=$rc"; exit 2; }
[ "$(git -C "$RW" status --porcelain | wc -l)" -eq 0 ] || { say "ОТКАЗ: scratch после reset грязно"; exit 2; }
say "префлайт зелёный (scratch сброшен на e574a17b0: $(git -C "$RW" rev-parse --short HEAD))"

say
say "=== deepen + окно ==="
git -C $LK fetch --deepen 200 origin master > /e/tmp/sync1618-deepen.out 2>&1
rc=$?
say "  fetch --deepen rc=$rc"
if [ $rc -ne 0 ]; then say "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: deepen (лог /e/tmp/sync1618-deepen.out)"; exit 2; fi
git -C $LK cat-file -t $BASE > /e/tmp/sync1618-basetype.out 2>&1; rc=$?
say "  тип родителя окна ($BASE): $(cat /e/tmp/sync1618-basetype.out) rc=$rc"
[ $rc -eq 0 ] || { say "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: родителя окна всё нет — deepen не достал"; exit 2; }
NWIN=$(git -C $LK rev-list --count ${BASE}..origin/master)
say "  окно от родителя до tip: $NWIN (ждём 21)"
[ "$NWIN" -eq 21 ] || { say "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: окно $NWIN, replay не запущен"; exit 2; }
[ "$(git -C $LK rev-list --merges ${BASE}..origin/master | wc -l)" -eq 0 ] || { say "ОТКАЗ: в окне есть мержи"; exit 2; }
git -C $LK rev-list --reverse ${BASE}..origin/master > "$SES/sync1618-window21.txt"
DIFFL=$(diff <(git -C $LK rev-list --reverse origin/master | tail -21 | sort) <(sort "$SES/sync1618-window21.txt") | wc -l)
say "  сверка со списком sync1617 (множества хешей): различий строк $DIFFL (ждём 0)"
[ "$DIFFL" -eq 0 ] || { say "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: множество окна изменилось"; exit 2; }

say
say "=== replay 21 ==="
DONE=0
while read -r h; do
  meta=$(git -C $LK show -s --format='%cn|%ce|%cI' "$h")
  cn=${meta%%|*}; rest=${meta#*|}; ce=${rest%%|*}; cd_=${rest#*|}
  GIT_COMMITTER_NAME="$cn" GIT_COMMITTER_EMAIL="$ce" GIT_COMMITTER_DATE="$cd_" \
    git -C "$RW" cherry-pick "$h" > /e/tmp/sync1618-pick.out 2>&1
  rc=$?
  if [ $rc -ne 0 ]; then
    say "ПРОВАЛ: cherry-pick $(git -C $LK rev-parse --short $h) rc=$rc — состояние сохранено, лог /e/tmp/sync1618-pick.out"
    git -C "$RW" diff --name-only --diff-filter=U | sed 's/^/    /'
    exit 1
  fi
  DONE=$((DONE+1))
done < "$SES/sync1618-window21.txt"
say "  cherry-pick: $DONE/21, tip=$(git -C "$RW" rev-parse --short HEAD)"
T1=$(git -C $LK rev-parse sync1617-replay^{tree})
T2=$(git -C $LK rev-parse origin/master^{tree})
if [ "$T1" != "$T2" ]; then
  say "ПРОВАЛ: дерево replay != дерево origin/master:"
  say "  $T1 vs $T2"
  git -C $LK diff --stat sync1617-replay origin/master | tail -8
  exit 1
fi
say "  гейт зелёный: дерево replay побайтово равно дереву origin/master ($T1)"

say
say "=== kit-all-sync <- sync1617-replay ==="
git -C $LK merge --no-commit --no-ff sync1617-replay > /e/tmp/sync1618-kitsync-merge.out 2>&1
rc=$?
say "  merge rc=$rc"
CONFL=$(git -C $LK diff --name-only --diff-filter=U)
if [ -n "$CONFL" ]; then
  say "  конфликты kit-all-sync (состояние сохранено):"
  echo "$CONFL" | sed 's/^/    /'
  FAIL=1
else
  say "  конфликтов нет; staged путей: $(git -C $LK status --porcelain | wc -l)"
fi

say
say "=== master <- origin/master ==="
MB=$(git -C $LK merge-base master origin/master)
mbrc=$?
say "  merge-base master origin/master: ${MB:-ПУСТО} (rc=$mbrc)"
if [ $mbrc -ne 0 ]; then
  say "  ПРОВЕРКА НЕ СОСТОЯЛАСЬ: общего предка нет даже после deepen — master не тронут"
  FAIL=1
else
  git -C "$LM" merge --no-commit --no-ff origin/master > /e/tmp/sync1618-master-merge.out 2>&1
  rc=$?
  say "  merge rc=$rc"
  CONFLM=$(git -C "$LM" diff --name-only --diff-filter=U)
  if [ -n "$CONFLM" ]; then
    say "  конфликты master (состояние сохранено):"
    echo "$CONFLM" | sed 's/^/    /'
    FAIL=1
  else
    say "  конфликтов нет; staged путей: $(git -C "$LM" status --porcelain | wc -l)"
  fi
fi

say
say "=== сводка ==="
say "  kit-all-sync: HEAD=$(git -C $LK rev-parse --short HEAD) MERGE_HEAD=$(git -C $LK rev-parse --short MERGE_HEAD 2>/dev/null) конфликтов=$(git -C $LK diff --name-only --diff-filter=U | wc -l)"
say "  master:       HEAD=$(git -C "$LM" rev-parse --short HEAD) MERGE_HEAD=$(git -C "$LM" rev-parse --short MERGE_HEAD 2>/dev/null) конфликтов=$(git -C "$LM" diff --name-only --diff-filter=U | wc -l)"
if [ $FAIL -eq 0 ]; then say "ОБА МЕРЖА В STAGED БЕЗ КОНФЛИКТОВ"; exit 0; fi
say "ЕСТЬ РАЗБОР/PNS — см. выше"; exit 1
