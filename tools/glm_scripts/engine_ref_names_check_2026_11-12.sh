#!/usr/bin/env bash
# Сверка ref-имён engine и контроль, что удалён именно мой MSG-файл.
set -u
E="/c/Projects/Strata-3060Ti/engine"
export LC_ALL=C.UTF-8

echo "=== remote ==="
git -C "$E" remote -v

echo
echo "=== refs/remotes ==="
git -C "$E" for-each-ref --format='%(refname) -> %(objectname:short)' refs/remotes | head -20

echo
echo "=== HEAD, main, upstream/main, origin/main ==="
for r in HEAD main refs/remotes/origin/main refs/remotes/upstream/main refs/remotes/fork/main; do
  printf '%-28s %s\n' "$r" "$(git -C "$E" rev-parse --short=9 "$r" 2>&1 | tr -d '\n')"
done

echo
echo "=== расход main против каждого удалённого main ==="
for r in refs/remotes/origin/main refs/remotes/upstream/main refs/remotes/fork/main; do
  git -C "$E" rev-parse -q --verify "$r" >/dev/null 2>&1 || { printf '  %s: НЕТ REF\n' "$r"; continue; }
  d="$(git -C "$E" rev-list --left-right --count main..."$r")"
  printf '  %-30s %s\n' "$r" "$d"
done

echo
echo "=== файлы тела коммита в .git ==="
ls "$E/.git/"MSG_* 2>/dev/null | grep -i 'prepush' && echo "МОЙ ФАЙЛ ЕЩЁ ЗДЕСЬ" || echo "моего MSG_prepush-main-sync-2026-11-12 нет (удалён)"
echo "всего MSG_* (чужие тоже): $(ls "$E/.git/"MSG_* 2>/dev/null | wc -l)"

echo
echo "=== рабочие деревья репозиториев ==="
for d in engine harness llama.cpp unlock; do
  p="/c/Projects/Strata-3060Ti/$d"
  [ -d "$p/.git" ] || [ -f "$p/.git" ] || { printf '  %-10s нет репы\n' "$d"; continue; }
  printf '  %-10s записей: %s\n' "$d" "$(git -C "$p" status --porcelain | wc -l)"
done
