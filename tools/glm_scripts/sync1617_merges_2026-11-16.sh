#!/usr/bin/env bash
# sync1617_merges_2026-11-16.sh — шаг 1 плана 16.11: слияния обоих апстримов.
#
# Что делает (локально, без сети кроме deepen):
#  A. engine: в main-дереве git merge --no-commit --no-ff baf16363b (upstream/main),
#     разбор: src/qwen35/q36_engine.cu = OURS целиком (наш per-layer mmq + super-chunk;
#     fused int8 путь апстрима в этот мерж не въедляет — портирование рычагов отдельная
#     задача), два workflow (.github/workflows/backends.yml, metal-build.yml) — наше
#     удаление сохраняется через git rm.
#  B. llama replay: 21 видимый коммит shallow-окна origin/master (5a4afd807..tip)
#     проигрываются cherry-pick поверх конца прежней replay-цепочки e574a17b0 (с сохранением
#     автора, компиттера и компиттер-даты источника). Гейт: дерево replay-ветки обязано
#     совпасть с деревом origin/master (тогда replay честен байт-в-байт).
#  C. llama kit-all-sync: git merge --no-commit --no-ff sync1617-replay (база mбержа —
#     e574a17b0, общий предок синт. цепочки; конфликты остаются неразобранными для ручного
#     разбора этим же прогоном не решаются).
#  D. llama master: fetch --deepen 200 origin master (добивает объекты между #32016 и окном),
#     затем merge --no-commit --no-ff origin/master в llama-master дереве.
#
# Коды выхода: 0 — все мержи в staged-состоянии без конфликтов; 1 — где-то конфликты или
# гейт не сошёлся (инвентарь напечатан, состояние сохранено, откат не выполнен);
# 2 — префлайт не прошёл, ничего не тронуто.
set -u
E=/c/Projects/Strata-3060Ti/engine
LK=/c/Projects/Strata-3060Ti/llama-kit
LM="/e/eXample/Documents/Source/Github/Strata-3060Ti/llama-master"
RW=/e/tmp/sync1617-replay
SES="/e/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-16_session"
ENG_TIP=baf16363b4403ef0ed4f538f5d5ed11c43fb9535
say() { echo "$@"; }

FAIL=0
say "=== A. префлайт ==="
[ "$(git -C $E rev-parse HEAD)" = "82f30fb8ab9277ea8ce05e6960393f7a1a7ea5f2" ] || { say "ОТКАЗ: engine HEAD не 82f30fb8a"; FAIL=2; }
[ "$(git -C $E status --porcelain | wc -l)" -eq 0 ] || { say "ОТКАЗ: engine main грязно"; FAIL=2; }
[ "$(git -C $LK rev-parse HEAD)" = "0f94ea77591898457db2eb703cb872dc3f8e23db" ] || { say "ОТКАЗ: llama-kit HEAD не 0f94ea775"; FAIL=2; }
[ "$(git -C $LK status --porcelain | wc -l)" -eq 0 ] || { say "ОТКАЗ: llama-kit грязно"; FAIL=2; }
[ "$(git -C "$LM" rev-parse HEAD)" = "ff9b2f619332f7787545658130b7d5c0d323168a" ] || { say "ОТКАЗ: llama-master HEAD не ff9b2f619"; FAIL=2; }
[ "$(git -C "$LM" status --porcelain | wc -l)" -eq 0 ] || { say "ОТКАЗ: llama-master грязно"; FAIL=2; }
N21=$(git -C $LK rev-list --count origin/master)
[ "$N21" -eq 21 ] || { say "ОТКАЗ: видимое окно origin/master = $N21, ждали 21"; FAIL=2; }
[ "$(git -C $LK rev-list --merges origin/master | wc -l)" -eq 0 ] || { say "ОТКАЗ: в окне есть мерж-коммиты"; FAIL=2; }
git -C $LK rev-list --reverse origin/master > "$SES/sync1617-window21.txt"
[ "$(wc -l < "$SES/sync1617-window21.txt")" -eq 21 ] || { say "ОТКАЗ: список окна не записан целиком"; FAIL=2; }
if [ $FAIL -ne 0 ]; then say "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: префлайт, ничего не тронуто"; exit 2; fi
say "префлайт зелёный: 3 дерева чисты, окно = 21 коммит, мержей нет"

say
say "=== B. engine merge + разбор ==="
git -C $E merge --no-commit --no-ff $ENG_TIP > /e/tmp/sync1617-engine-merge.out 2>&1
rc=$?
say "  merge rc=$rc (1 с конфликтами — ожидаемо)"
CONFL=$(git -C $E diff --name-only --diff-filter=U | tr '\n' ' ')
say "  конфликты: $CONFL"
if [ "$CONFL" != ".github/workflows/backends.yml .github/workflows/metal-build.yml src/qwen35/q36_engine.cu " ]; then
  say "ПРОВАЛ: список конфликтов engine не совпал с ожидаемым — разбор не выполнен, состояние сохранено"
  exit 1
fi
git -C $E checkout --ours -- src/qwen35/q36_engine.cu; rc1=$?
git -C $E add -- src/qwen35/q36_engine.cu; rc2=$?
[ $rc1 -eq 0 ] && [ $rc2 -eq 0 ] || { say "ПРОВАЛ: checkout/add q36_engine.cu rc=$rc1/$rc2"; exit 1; }
# маркеров конфликта в файле быть не должно
grep -c -e '^<<<<<<<' -e '^>>>>>>>' "$E/src/qwen35/q36_engine.cu" > /e/tmp/sync1617-engine-markers.out 2>&1
rc=$?
MARK=$(cat /e/tmp/sync1617-engine-markers.out)
say "  маркеров конфликта в q36_engine.cu: $MARK"
[ "$MARK" = "0" ] || { say "ПРОВАЛ: в файле остались маркеры"; exit 1; }
git -C $E rm -q -- .github/workflows/backends.yml .github/workflows/metal-build.yml; rc=$?
[ $rc -eq 0 ] || { say "ПРОВАЛ: git rm workflow rc=$rc"; exit 1; }
LEFT=$(git -C $E diff --name-only --diff-filter=U | wc -l)
say "  неразобранных конфликтов: $LEFT (ждём 0)"
[ "$LEFT" -eq 0 ] || { say "ПРОВАЛ: после разбора остались конфликты"; exit 1; }
STAGED=$(git -C $E status --porcelain | wc -l)
say "  engine: мерж замёржен в staged, путей в индексе: $STAGED (не коммитим — шаг 1b)"

say
say "=== C. llama replay 21 коммита поверх e574a17b0 ==="
git -C $LK worktree add "$RW" -b sync1617-replay e574a17b0 > /e/tmp/sync1617-worktree.out 2>&1
rc=$?
[ $rc -eq 0 ] || { say "ПРОВАЛ: worktree add rc=$rc (лог /e/tmp/sync1617-worktree.out)"; exit 1; }
DONE=0
while read -r h; do
  meta=$(git -C $LK show -s --format='%cn|%ce|%cI' "$h")
  cn=${meta%%|*}; rest=${meta#*|}; ce=${rest%%|*}; cd_=${rest#*|}
  GIT_COMMITTER_NAME="$cn" GIT_COMMITTER_EMAIL="$ce" GIT_COMMITTER_DATE="$cd_" \
    git -C "$RW" cherry-pick "$h" > /e/tmp/sync1617-pick.out 2>&1
  rc=$?
  if [ $rc -ne 0 ]; then
    say "ПРОВАЛ: cherry-pick $h rc=$rc — состояние сохранено для разбора, лог /e/tmp/sync1617-pick.out"
    git -C "$RW" status --porcelain | head -10
    exit 1
  fi
  DONE=$((DONE+1))
done < "$SES/sync1617-window21.txt"
say "  cherry-pick: $DONE/21"
T1=$(git -C $LK rev-parse sync1617-replay^{tree})
T2=$(git -C $LK rev-parse origin/master^{tree})
say "  гейт деревьев: replay=$T1 upstream=$T2"
if [ "$T1" != "$T2" ]; then
  say "ПРОВАЛ: дерево replay не равно дереву origin/master — отличия:"
  git -C $LK diff --stat sync1617-replay origin/master | tail -5
  exit 1
fi
say "  дерево replay побайтово равно дереву origin/master"

say
say "=== D. kit-all-sync <- sync1617-replay ==="
git -C $LK merge --no-commit --no-ff sync1617-replay > /e/tmp/sync1617-kitsync-merge.out 2>&1
rc=$?
say "  merge rc=$rc"
CONFL=$(git -C $LK diff --name-only --diff-filter=U)
if [ -n "$CONFL" ]; then
  say "  конфликты kit-all-sync (разбор ручной, состояние сохранено):"
  echo "$CONFL" | sed 's/^/    /'
  FAIL=1
else
  say "  конфликтов нет; staged путей: $(git -C $LK status --porcelain | wc -l)"
fi

say
say "=== E. master <- origin/master (после deepen) ==="
git -C $LK fetch --deepen 200 origin master > /e/tmp/sync1617-deepen.out 2>&1
rc=$?
say "  fetch --deepen rc=$rc"
if [ $rc -ne 0 ]; then
  say "  ПРОВЕРКА НЕ СОСТОЯЛАСЬ: deepen не выполнен (лог /e/tmp/sync1617-deepen.out), master не тронут"
  FAIL=1
else
  MB=$(git -C $LK merge-base master origin/master)
  mbrc=$?
  say "  merge-base master origin/master: ${MB:-ПУСТО} (rc=$mbrc)"
  if [ $mbrc -ne 0 ]; then
    say "  ПРОВАЛ: после deepen общего предка всё равно нет — master не тронут"
    FAIL=1
  else
    git -C "$LM" merge --no-commit --no-ff origin/master > /e/tmp/sync1617-master-merge.out 2>&1
    rc=$?
    say "  merge rc=$rc"
    CONFLM=$(git -C "$LM" diff --name-only --diff-filter=U)
    if [ -n "$CONFLM" ]; then
      say "  конфликты master (разбор ручной, состояние сохранено):"
      echo "$CONFLM" | sed 's/^/    /'
      FAIL=1
    else
      say "  конфликтов нет; staged путей: $(git -C "$LM" status --porcelain | wc -l)"
    fi
  fi
fi

say
say "=== сводка ==="
say "  engine main:    HEAD=$(git -C $E rev-parse --short HEAD) MERGE_HEAD=${MBE:-$(git -C $E rev-parse --short MERGE_HEAD 2>/dev/null)} конфликтов=$(git -C $E diff --name-only --diff-filter=U | wc -l)"
say "  kit-all-sync:   HEAD=$(git -C $LK rev-parse --short HEAD) конфликтов=$(git -C $LK diff --name-only --diff-filter=U | wc -l)"
say "  master:         HEAD=$(git -C "$LM" rev-parse --short HEAD) конфликтов=$(git -C "$LM" diff --name-only --diff-filter=U | wc -l)"
say "  replay-ветка:   sync1617-replay=$(git -C $LK rev-parse --short sync1617-replay) дерево=origin/master"
if [ $FAIL -eq 0 ]; then say "ВСЕ ТРИ СЛИЯНИЯ В STAGED БЕЗ КОНФЛИКТОВ"; exit 0; fi
say "ЕСТЬ РАЗБОР: конфликты/PNS выше, состояние во всех деревьях сохранено"; exit 1
