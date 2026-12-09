#!/usr/bin/env bash
# Синк kit-all-sync (llama-kit) на 3 свежих коммита origin/master со страховкой.
set -u
KIT='C:/Projects/Strata-3060Ti/llama-kit'
MAIN='C:/Projects/Strata-3060Ti/llama.cpp'

cd "$KIT" || { echo "NO llama-kit"; exit 9; }

echo "=== preflight"
git status --porcelain | head -5
echo "dirty_lines=$(git status --porcelain | wc -l)"
echo "HEAD=$(git log -1 --format='%h %s')"
echo "parents_of_HEAD=$(git log -1 --format=%P)"

echo
echo "=== insurance tags"
git tag backup-kitall-sync-20261111b HEAD^{commit} && echo "tagged kit-all-sync -> $(git rev-parse --short backup-kitall-sync-20261111b)"
git -C "$MAIN" tag backup-kit-all-20261111b kit-all && echo "tagged kit-all      -> $(git -C "$MAIN" rev-parse --short backup-kit-all-20261111b)"

echo
echo "=== incoming"
git log --format='  %h %ad %s' --date=short HEAD..origin/master

echo
echo "=== merge"
git merge --no-ff origin/master -m "RU: синк: kit-all догнал origin/master (3 коммита апстрима)"
rc=$?
echo "rc_merge=$rc"

echo
echo "=== post"
if [ "$rc" -eq 0 ]; then
  git log -1 --format='%h %p %s'
  echo "ahead of origin/master: $(git rev-list --count origin/master..HEAD)"
  echo "behind origin/master:   $(git rev-list --count HEAD..origin/master)"
  echo "stat vs first parent:"
  git diff --stat HEAD^1 HEAD | tail -5
else
  echo "CONFLICTS:"
  git status --short | head -40
fi
