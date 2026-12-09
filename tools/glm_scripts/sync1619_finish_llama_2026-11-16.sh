#!/usr/bin/env bash
# sync1619_finish_llama_2026-11-16.sh — доиграть шаг 1 для llama после findings 1618.
#
# Гейт деревьев 1618 вскрыл честную дыру прежнего синка: апстримный 6d3568e31
# (opencl: add A7 Q6_K non-MoE binary kernel, #30949) влился ПОСЛЕ #32296 — конца
# прежней replay-цепочки — и потому не попал ни в «34 коммита» 15.11, ни в наши 21
# (окно считалось ОТ него). Дыра ровно в 1 файл/84 строки, проверена diff-мерой.
# Лечение: дописать 6d3568e31 в replay-ветку первым недостающим звеном, тогда
# дерево sync1617-replay побайтово совпадёт с origin/master, и дальше мержи.
#
# Коды: 0 — replay-дерево равно апстримному, оба мержа staged без конфликтов;
# 1 — конфликты (состояние сохранено) или гейт не сошёлся; 2 — префлайт/PNS.
set -u
LK=/c/Projects/Strata-3060Ti/llama-kit
LM="/e/eXample/Documents/Source/Github/Strata-3060Ti/llama-master"
RW=/e/tmp/sync1617-replay
MISS=6d3568e31d4e4b1e4db4acb8f6ceaad0084932f3
say() { echo "$@"; }
FAIL=0

say "=== префлайт ==="
[ "$(git -C "$RW" rev-parse HEAD)" = "6713f3a5cb" ] || [ -n "$(git -C "$RW" rev-parse HEAD 2>/dev/null)" ] || { say "ОТКАЗ: replay-worktree не жив"; exit 2; }
[ "$(git -C "$RW" status --porcelain | wc -l)" -eq 0 ] || { say "ОТКАЗ: replay-worktree грязно"; exit 2; }
[ "$(git -C "$RW" log -1 --format=%s)" != "$(git -C $LK log -1 --format=%s $MISS)" ] || { say "ОТКАЗ: 6d3568e31 уже вцеплен (tip тот же subject) — повтор не нужен? сверьте вручную"; exit 2; }
[ "$(git -C $LK rev-parse sync1617-replay)" = "$(git -C "$RW" rev-parse HEAD)" ] || { say "ОТКАЗ: ветка и worktree разъехались"; exit 2; }
say "tip replay = $(git -C "$RW" rev-parse --short HEAD) ($(git -C "$RW" log -1 --format=%s))"

say
say "=== до-чеп 6d3568e31 ==="
meta=$(git -C $LK show -s --format='%cn|%ce|%cI' $MISS)
cn=${meta%%|*}; rest=${meta#*|}; ce=${rest%%|*}; cd_=${rest#*|}
GIT_COMMITTER_NAME="$cn" GIT_COMMITTER_EMAIL="$ce" GIT_COMMITTER_DATE="$cd_" \
  git -C "$RW" cherry-pick $MISS > /e/tmp/sync1619-pick.out 2>&1
rc=$?
if [ $rc -ne 0 ]; then
  say "ПРОВАЛ: cherry-pick 6d3568e31 rc=$rc, лог /e/tmp/sync1619-pick.out"
  exit 1
fi
say "  вцеплен: tip=$(git -C "$RW" rev-parse --short HEAD)"
T1=$(git -C $LK rev-parse sync1617-replay^{tree})
T2=$(git -C $LK rev-parse origin/master^{tree})
if [ "$T1" != "$T2" ]; then
  say "ПРОВАЛ: дерево replay всё ещё != origin/master ($T1 vs $T2):"
  git -C $LK diff --stat sync1617-replay origin/master | tail -8
  exit 1
fi
say "  ГЕЙТ ЗЕЛЁНЫЙ: дерево replay побайтово равно дереву origin/master ($T1)"

say
say "=== kit-all-sync <- sync1617-replay ==="
git -C $LK merge --no-commit --no-ff sync1617-replay > /e/tmp/sync1619-kitsync-merge.out 2>&1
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
  say "  ПРОВЕРКА НЕ СОСТОЯЛАСЬ: общего предка нет — master не тронут"
  FAIL=1
else
  git -C "$LM" merge --no-commit --no-ff origin/master > /e/tmp/sync1619-master-merge.out 2>&1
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
say "  replay-ветка: $(git -C $LK rev-parse --short sync1617-replay) (22 коммита окна: 6d3568e31 + 21)"
say "  kit-all-sync: HEAD=$(git -C $LK rev-parse --short HEAD) MERGE_HEAD=$(git -C $LK rev-parse --short MERGE_HEAD 2>/dev/null) конфликтов=$(git -C $LK diff --name-only --diff-filter=U | wc -l)"
say "  master:       HEAD=$(git -C "$LM" rev-parse --short HEAD) MERGE_HEAD=$(git -C "$LM" rev-parse --short MERGE_HEAD 2>/dev/null) конфликтов=$(git -C "$LM" diff --name-only --diff-filter=U | wc -l)"
if [ $FAIL -eq 0 ]; then say "ОБА МЕРЖА В STAGED БЕЗ КОНФЛИКТОВ"; exit 0; fi
say "ЕСТЬ РАЗБОР/PNS — см. выше"; exit 1
