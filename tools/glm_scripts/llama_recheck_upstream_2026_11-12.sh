#!/usr/bin/env bash
# Свежий статус сборки llama.cpp: апстрим origin/master против наших веток и форка.
set -u
LC="/c/Projects/Strata-3060Ti/llama.cpp"
export LC_ALL=C.UTF-8

echo "=== remote ==="
git -C "$LC" remote -v

echo
echo "=== fetch --prune origin ==="
git -C "$LC" fetch --prune origin 2>&1 | tail -20; rc=$?
echo "fetch rc=$rc"

echo
echo "=== tips ==="
printf 'origin/master      = %s\n' "$(git -C "$LC" rev-parse --short=9 origin/master)"
printf 'master             = %s\n' "$(git -C "$LC" rev-parse --short=9 master 2>/dev/null || echo NO-REF)"
printf 'kit-all-sync       = %s\n' "$(git -C "$LC" rev-parse --short=9 kit-all-sync)"
printf 'bench-3060ti       = %s\n' "$(git -C "$LC" rev-parse --short=9 bench-3060ti)"
for r in fork/kit-all-sync fork/bench-3060ti; do
  printf '%-19s = %s\n' "$r" "$(git -C "$LC" rev-parse --short=9 "$r" 2>/dev/null || echo NO-REF)"
done

echo
echo "=== новые апстрим-коммиты поверх наших баз ==="
for base in 81f21f4b2 0fb8f1577 a8575a3ef 3cf03257f; do
  n="$(git -C "$LC" rev-list --count "$base..origin/master" 2>/dev/null || echo ERR)"
  printf '  %s..origin/master = %s\n' "$base" "$n"
done

echo
echo "=== наши ветки против origin/master (левый=наш уникальный, правый=апстрим новый) ==="
for br in kit-all-sync bench-3060ti master; do
  d="$(git -C "$LC" rev-list --left-right --count "$br...origin/master" 2>/dev/null || echo ERR)"
  printf '  %-14s %s\n' "$br" "$d"
done

echo
echo "=== ancestry: входит ли апстрим tip в наши ветки ==="
for br in kit-all-sync bench-3060ti; do
  if git -C "$LC" merge-base --is-ancestor origin/master "$br" 2>/dev/null; then
    printf '  %s: origin/master В СОСТАВЕ\n' "$br"
  else
    printf '  %s: origin/master НЕ в составе (отстаём)\n' "$br"
  fi
done

echo
echo "=== сверка локальный tip против форка ==="
for pair in "kit-all-sync fork/kit-all-sync" "bench-3060ti fork/bench-3060ti"; do
  set -- $pair
  l="$(git -C "$LC" rev-parse "$1" 2>/dev/null || echo NA)"
  f="$(git -C "$LC" rev-parse "$2" 2>/dev/null || echo NA)"
  [ "$l" = "$f" ] && v="РАВНЫ" || v="РАСХОЖДЕНИЕ"
  printf '  %-16s %s (%s)\n' "$1" "$v" "$(git -C "$LC" rev-parse --short=9 "$1" 2>/dev/null || echo NA)"
done

echo
echo "=== пересечение новых апстрим-файлов с нашими патчами ==="
git -C "$LC" diff --name-only 81f21f4b2..origin/master 2>/dev/null | head -60

echo
echo "=== состояние рабочего дерева ==="
git -C "$LC" status --porcelain | head -10
echo "записей: $(git -C "$LC" status --porcelain | wc -l)"
