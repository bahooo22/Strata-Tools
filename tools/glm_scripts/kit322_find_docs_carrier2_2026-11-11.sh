#!/usr/bin/env bash
# Второй срез поиска git-носителя витрины. Первый срез ([ -d .git ]) молча пропустил
# git worktree, у которых .git — файл. Меряем: все деревья с .git любого типа и по
# каждому — ищем в ИНДЕКСЕ прежние документы витрины по именам. Только чтение.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
R='C:/Projects/Strata-3060Ti'

echo "=== все git-деревья (каталог ИЛИ worktree-файл), глубина 2 ==="
find "$R" -maxdepth 2 -name .git -printf '%p\n' 2>/dev/null | while read -r g; do
  d=$(dirname "$g")
  printf '  %-58s HEAD=%s  ветка=%s  .git=%s\n' \
    "$(basename "$d")" \
    "$(git -C "$d" log -1 --format='%h' 2>/dev/null)" \
    "$(git -C "$d" rev-parse --abbrev-ref HEAD 2>/dev/null)" \
    "$([ -f "$g" ] && echo файл || echo каталог)"
done

echo
echo "=== где в индексе прежние документы витрины ==="
find "$R" -maxdepth 2 -name .git 2>/dev/null | while read -r g; do
  d=$(dirname "$g")
  for pat in upstreams-2026-11-07 portable-kit sync-audit research/; do
    n=$(git -C "$d" ls-files | grep -c -- "$pat" || true)
    [ "$n" = "0" ] && continue
    echo "  $(basename "$d"): '$pat' -> $n"
    git -C "$d" ls-files | grep -- "$pat" | head -8 | sed 's/^/      /'
  done
done

echo
echo "=== сколько всего md в индексе по каждому дереву (топ-каталоги) ==="
find "$R" -maxdepth 2 -name .git 2>/dev/null | while read -r g; do
  d=$(dirname "$g")
  echo "  $(basename "$d"): md=$(git -C "$d" ls-files '*.md' | wc -l)  docs/=$(git -C "$d" ls-files 'docs/*' | wc -l)"
done

echo
echo "=== vitrine docs: реальные файлы и их пары ==="
for f in "$R/docs/reports"/2026-11-11-portable-kit* "$R/docs/upstream"/2026-11-11-sync-audit*; do
  [ -e "$f" ] || continue
  printf '  %s  %s байт  %s\n' "$f" "$(stat -c %s "$f")" "$(stat -c %y "$f" | cut -c1-16)"
done
