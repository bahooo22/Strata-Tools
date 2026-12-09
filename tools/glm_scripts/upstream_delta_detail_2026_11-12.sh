#!/usr/bin/env bash
# Мерка 4: содержит ли kit-all-sync базу a8575a3ef; задевают ли 10 новых коммитов llama наши пути;
# и что представляют собой 5 «чужих» коммитов в origin/main Страты (контент или только merge-шишки).
set -u
S="/c/Projects/Strata-3060Ti"
E="$S/engine"
L="$S/llama.cpp"

echo "##### llama.cpp: ancestry #####"
echo "  a8575a3ef (база вчерашнего синка) предок kit-all-sync? $(git -C "$L" merge-base --is-ancestor a8575a3ef kit-all-sync && echo ДА || echo НЕТ)"
echo "  81f21f4b2 (merge-base kit-all-sync/master) предок a8575a3ef? $(git -C "$L" merge-base --is-ancestor 81f21f4b2 a8575a3ef && echo ДА || echo НЕТ)"
echo "  коммитов между 81f21f4b2 и a8575a3ef: $(git -C "$L" rev-list --count 81f21f4b2..a8575a3ef)"
echo "  наши коммиты на kit-all-sync (81f21f4b2..kit-all-sync):"
git -C "$L" log --format='      %h %cd %s' --date=short 81f21f4b2..kit-all-sync | head -20
echo "  tips для сверки:"
for b in kit-all-sync kit-all bench-3060ti master backup/kit-all-sync-2026-11-12; do
  echo "      $b -> $(git -C "$L" rev-parse --short "$b")  merge-base с master: $(git -C "$L" rev-parse --short "$(git -C "$L" merge-base "$b" origin/master)")  наших: $(git -C "$L" rev-list --count "$(git -C "$L" merge-base "$b" origin/master)..$b")"
done

echo
echo "##### llama.cpp: 10 новых коммитов — задевают ли наши патчные файлы #####"
OUR=$(git -C "$L" diff --name-only 81f21f4b2..kit-all-sync | sort -u)
NEW=$(git -C "$L" diff --name-only a8575a3ef..origin/master | sort -u)
echo "  файлов в наших правках kit-all-sync: $(printf '%s\n' "$OUR" | grep -c .)"
echo "  файлов в новых коммитах апстрима   : $(printf '%s\n' "$NEW" | grep -c .)"
echo "  пересечение:"
comm -12 <(printf '%s\n' "$OUR") <(printf '%s\n' "$NEW") | sed 's/^/      /'
echo "  контрольный список новых файлов апстрима:"
printf '%s\n' "$NEW" | sed 's/^/      /'

echo
echo "##### Страта: 5 коммитов origin/main, которых нет в локальном HEAD #####"
echo "  деревья HEAD против origin/main (пусто = контент идентичен, дело только в merge-шишках):"
git -C "$E" diff --stat HEAD origin/main | tail -8
echo "  upstream/main предок origin/main? $(git -C "$E" merge-base --is-ancestor upstream/main origin/main && echo ДА || echo НЕТ)"
echo "  upstream/main предок нашего HEAD?  $(git -C "$E" merge-base --is-ancestor upstream/main HEAD && echo ДА || echo НЕТ)"
echo "  patch-id-сверка (git cherry): наши коммиты, которых нет в origin/main (-) и их нет у них (+):"
git -C "$E" cherry origin/main HEAD | sed 's/^/      /' | head -20
