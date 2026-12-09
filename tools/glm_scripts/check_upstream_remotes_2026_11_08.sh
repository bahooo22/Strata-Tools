#!/usr/bin/env bash
# Все remote каждого репозитория и отставание HEAD от каждого upstream-рефа.
set -u
for r in C:/Projects/Strata-3060Ti/engine C:/Projects/Strata-3060Ti/llama-master; do
  echo "===== $r"
  git -C "$r" remote -v | sed 's/^/  /'
  echo "  HEAD=$(git -C "$r" rev-parse --short HEAD) ветка=$(git -C "$r" rev-parse --abbrev-ref HEAD)"
  for ref in $(git -C "$r" for-each-ref --format='%(refname:short)' refs/remotes | grep -Ev '/HEAD$'); do
    b=$(git -C "$r" rev-list --count "HEAD..$ref" 2>/dev/null || echo '?')
    a=$(git -C "$r" rev-list --count "$ref..HEAD" 2>/dev/null || echo '?')
    echo "  vs $ref: behind=$b ahead=$a tip=$(git -C "$r" rev-parse --short "$ref")"
  done
done
