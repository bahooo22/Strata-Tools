#!/usr/bin/env bash
# Шаг 1b: страховочные рефы (в прошлый раз не создались: вызовы были без -C) + повторный гейт дерева.
set -u
E="/c/Projects/Strata-3060Ti/engine"
git -C "$E" update-ref refs/backup/prepush-engine-main-2026-11-12 37d34a9a
r1=$?
git -C "$E" update-ref refs/backup/prepush-engine-originmain-2026-11-12 8de979c2
r2=$?
echo "  update-ref rc: $r1 / $r2"
echo "  страховка main   : $(git -C "$E" rev-parse --short refs/backup/prepush-engine-main-2026-11-12)"
echo "  страховка origin : $(git -C "$E" rev-parse --short refs/backup/prepush-engine-originmain-2026-11-12)"
echo
echo "  ГЕЙТ 1 (дерево мержа против прежнего HEAD):"
git -C "$E" diff --exit-code refs/backup/prepush-engine-main-2026-11-12 HEAD
g1=$?
echo "      rc=$g1 (0 = байт-в-байт одинаковое дерево)"
echo "  ГЕЙТ 2 (наш прежний tip — предок нового): $(git -C "$E" merge-base --is-ancestor 37d34a9a HEAD && echo ДА || echo НЕТ)"
echo "  ГЕЙТ 3 (tip форка — предок нового): $(git -C "$E" merge-base --is-ancestor origin/main HEAD && echo ДА || echo НЕТ)"
echo "  ГЕЙТ 4 (рабочее дерево чисто): $(git -C "$E" status --porcelain | wc -l) записей"
echo "  что пушим: main -> $(git -C "$E" rev-parse --short HEAD)  (origin/main = $(git -C "$E" rev-parse --short origin/main))"
echo "  count у них/у нас после мержа: $(git -C "$E" rev-list --left-right --count origin/main...HEAD | tr '\t' ' ')"
