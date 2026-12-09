#!/usr/bin/env bash
# Состояние синхронизации с GitHub: для каждого репозитория — remote, HEAD, upstream,
# отставание/опережение и последние upstream-коммиты. Только fetch и чтение.
set -u
REPOS="
C:/Projects/Strata-3060Ti/engine
C:/Projects/Strata-3060Ti/engine-q4kd
C:/Projects/Strata-3060Ti/llama-master
C:/Projects/Strata-3060Ti/llama-3cf
C:/Projects/Strata-3060Ti/harness
"

for r in $REPOS; do
  echo "===== $r"
  if [ ! -d "$r/.git" ] && [ ! -f "$r/.git" ]; then
    echo "  не git-репозиторий"
    continue
  fi
  git -C "$r" fetch --quiet --all --prune 2>&1 | head -n 3
  echo "  remote: $(git -C "$r" remote -v | head -n 1)"
  echo "  HEAD:   $(git -C "$r" rev-parse --short HEAD) $(git -C "$r" log -1 --format=%s | cut -c1-70)"
  up=$(git -C "$r" rev-parse --abbrev-ref --symbolic-full-name '@{u}' 2>/dev/null) || up=""
  if [ -z "$up" ]; then
    echo "  upstream: нет"
  else
    echo "  upstream: $up = $(git -C "$r" rev-parse --short '@{u}')"
    echo "  behind: $(git -C "$r" rev-list --count HEAD..@{u})  ahead: $(git -C "$r" rev-list --count @{u}..HEAD)"
    git -C "$r" log --oneline HEAD..@{u} | head -n 8 | sed 's/^/    new: /'
  fi
  echo "  branches:"
  git -C "$r" branch -vv --no-color | head -n 6 | sed 's/^/    /'
  echo "  worktrees:"
  git -C "$r" worktree list --porcelain 2>/dev/null | grep '^worktree ' | sed 's/^worktree /    /'
done
