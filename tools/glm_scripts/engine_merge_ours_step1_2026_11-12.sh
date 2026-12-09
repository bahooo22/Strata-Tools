#!/usr/bin/env bash
# Шаг 1 (без пуша): страховочные рефы, мерж origin/main стратегией -s ours, гейт «дерево не тронуто».
set -u
E="/c/Projects/Strata-3060Ti/engine"
BODY=".git/MSG_prepush-main-sync-2026-11-12"

echo "  до: HEAD=$(git -C "$E" rev-parse --short HEAD)  origin/main=$(git -C "$E" rev-parse --short origin/main)"
tree_before=$(git -C "$E" rev-parse HEAD^{tree})
git update-ref refs/backup/prepush-engine-main-2026-11-12 "$(git -C "$E" rev-parse HEAD)"
git update-ref refs/backup/prepush-engine-originmain-2026-11-12 "$(git -C "$E" rev-parse origin/main)"
echo "  страховка: $(git -C "$E" rev-parse --short refs/backup/prepush-engine-main-2026-11-12) / $(git -C "$E" rev-parse --short refs/backup/prepush-engine-originmain-2026-11-12)"

git -C "$E" merge -s ours -F "$BODY" origin/main
rc=$?
echo "  rc(merge)=$rc"
if [ "$rc" -ne 0 ]; then echo "  мерж не состоялся — ничего не пушим"; exit $rc; fi

tree_after=$(git -C "$E" rev-parse HEAD^{tree})
echo "  после: HEAD=$(git -C "$E" rev-parse --short HEAD)  parents=$(git -C "$E" log -1 --format='%p')"
echo "  дерево до : $tree_before"
echo "  дерево после: $tree_after"
git -C "$E" diff --exit-code refs/backup/prepush-engine-main-2026-11-12 HEAD >/dev/null 2>&1
gate=$?
echo "  ГЕЙТ дерево-в-дерево: rc=$gate (0 = байт-в-байт одинаковое)"
echo "  numstat мерж-коммита (пуст = совпадает с гейтом):"
git -C "$E" show --numstat --format='%h %s' HEAD | sed 's/^/      /'
echo "  пуш будет fast-forward? ancestor origin/main в HEAD: $(git -C "$E" merge-base --is-ancestor origin/main HEAD && echo ДА || echo НЕТ)"
echo "  ahead/behind против origin/main: $(git -C "$E" rev-list --left-right --count origin/main...HEAD | tr '\t' ' '  )  (у них/у нас)"
echo "  рабочее дерево после мержа: $(git -C "$E" status --porcelain | wc -l) записей"
