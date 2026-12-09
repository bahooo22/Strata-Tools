#!/usr/bin/env bash
# Приёмка патча Strata #5467: worktree от head 04d13e7a, применить, снять numstat и untracked.
set -u
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session"
OUT="$G/pr-numstat-strata.txt"

{
  echo "===== strata: worktree от 04d13e7a"
  git -C "C:/Projects/Strata-3060Ti/engine" worktree add --detach "E:/tmp/verify-strata-pr" 04d13e7a 2>&1 | tail -n 1
  cd "E:/tmp/verify-strata-pr" || exit 1
  echo "HEAD=$(git rev-parse --short HEAD)"
  git apply "$G/patches/strata-5467-compliance.patch"; echo "apply_rc=$?"
  echo "== numstat (tracked) =="
  git diff --numstat
  echo "== status (untracked тоже) =="
  git status --short | head -n 12
  echo "== размеры новых файлов =="
  for f in $(git ls-files --others --exclude-standard); do printf '%s ' "$f"; wc -l < "$f"; done
} > "$OUT" 2>&1
echo "written: $OUT"
tail -n 20 "$OUT"
