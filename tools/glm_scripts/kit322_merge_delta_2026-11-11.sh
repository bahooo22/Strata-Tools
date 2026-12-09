#!/usr/bin/env bash
# Дельта merge-коммита kit-all-sync относительно первого родителя - цифры для тела.
set -u
KIT='C:/Projects/Strata-3060Ti/llama-kit'
cd "$KIT" || exit 9

echo "=== HEAD"
git log -1 --format='%h %p %s'
echo
echo "=== numstat vs first parent"
git diff --numstat HEAD^1 HEAD
echo
echo "total: $(git diff --shortstat HEAD^1 HEAD)"
echo
echo "=== upstream commits folded in"
git log --format='  %h %ad %an %s' --date=short HEAD^1..HEAD^2
echo
echo "=== do the touched upstream files collide with our own edits?"
for f in src/llama-context.cpp src/llama-graph.cpp src/llama-graph.h; do
  echo "--- $f"
  echo "    наша история правок: $(git log --oneline origin/master..HEAD -- $f | wc -l) коммита"
  git log --format='      %h %s' origin/master..HEAD -- "$f" | head -4
done
echo
echo "=== our own commits ahead of upstream (13)"
git log --format='  %h %ad %s' --date=short origin/master..HEAD
echo
echo "=== build dirs and current kit binaries"
ls -l --time-style=+%H:%M "$KIT/build-kit/bin/llama-server.exe" "$KIT/build-kit/bin/ggml-cuda.dll" 2>/dev/null
