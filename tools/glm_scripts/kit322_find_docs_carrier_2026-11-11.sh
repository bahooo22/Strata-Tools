#!/usr/bin/env bash
# Поиск git-носителя для документов витрины (docs/upstream, docs/reports).
# Витрина C:/Projects/Strata-3060Ti/docs вне git, поэтому меряем: в каком дереве
# уже лежат ЗАКОММИЧЕННЫЕ копии прежних отчётов и какой у дерева remote. Только чтение.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
R='C:/Projects/Strata-3060Ti'

echo "=== git-деревья контейнера ==="
for D in "$R"/*/; do
  [ -d "$D/.git" ] || continue
  echo "  $(basename "$D")  HEAD=$(git -C "$D" log -1 --format='%h' 2>/dev/null)  ветка=$(git -C "$D" rev-parse --abbrev-ref HEAD 2>/dev/null)"
done

echo
echo "=== где в индексе живут docs/upstream и docs/reports ==="
for D in "$R"/*/; do
  [ -d "$D/.git" ] || continue
  n=$(git -C "$D" ls-files | grep -c '^docs/\(upstream\|reports\)/' || true)
  echo "  $(basename "$D"): файлов docs/{upstream,reports} в индексе = $n"
  [ "$n" = "0" ] && continue
  git -C "$D" ls-files | grep '^docs/\(upstream\|reports\)/' | sed 's/^/      /'
done

echo
echo "=== прежний отчёт portable-kit: есть ли в каком индексе ==="
for D in "$R"/*/; do
  [ -d "$D/.git" ] || continue
  hits=$(git -C "$D" ls-files | grep -c 'portable-kit' || true)
  [ "$hits" = "0" ] || echo "  $(basename "$D"): portable-kit путей в индексе = $hits"
done

echo
echo "=== витрина: git-статус корня контейнера и docs ==="
git -C "$R" rev-parse --is-inside-work-tree 2>&1 | sed 's/^/  корень: /'
for f in "$R/docs/.git" "$R/docs/upstream/.git"; do
  [ -e "$f" ] && echo "  ЕСТЬ $f" || echo "  нет   $f"
done
echo "  docs/upstream на диске:"
ls -1 "$R/docs/upstream" 2>/dev/null | sed 's/^/      /'

echo
echo "=== remote-ы деревьев с docs ==="
for D in "$R"/engine "$R"/harness "$R"/llama.cpp; do
  [ -d "$D/.git" ] || continue
  echo "  $(basename "$D"): $(git -C "$D" remote -v | head -2 | tr '\n' ' ')"
done
