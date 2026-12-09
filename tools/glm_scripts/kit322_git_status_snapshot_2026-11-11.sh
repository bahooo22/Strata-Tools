#!/usr/bin/env bash
# Снимок незакоммиченного по всем git-деревьям контейнера: что из правок этого вечера
# ещё не в истории, и где висят worktree. Только чтение, ничего не правит.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
R='C:/Projects/Strata-3060Ti'

find "$R" -maxdepth 2 -name .git 2>/dev/null | sort | while read -r g; do
  d=$(dirname "$g")
  n=$(basename "$d")
  mod=$(git -C "$d" status --porcelain 2>/dev/null | grep -vc '^??' || true)
  unt=$(git -C "$d" status --porcelain 2>/dev/null | grep -c '^??' || true)
  ahead=$(git -C "$d" rev-list --count '@{upstream}..HEAD' 2>/dev/null || echo 'нет-апстрима')
  printf '%-20s HEAD=%-11s ветка=%-24s изменённых=%-3s untracked=%-3s впереди-апстрима=%s\n' \
    "$n" "$(git -C "$d" log -1 --format='%h' 2>/dev/null)" "$(git -C "$d" rev-parse --abbrev-ref HEAD 2>/dev/null)" "$mod" "$unt" "$ahead"
  if [ "$mod" != "0" ]; then
    git -C "$d" status --porcelain 2>/dev/null | grep -v '^??' | head -12 | sed 's/^/      M /'
  fi
  if [ "$unt" != "0" ]; then
    git -C "$d" status --porcelain 2>/dev/null | grep '^??' | head -12 | sed 's/^/      ? /'
  fi
done
