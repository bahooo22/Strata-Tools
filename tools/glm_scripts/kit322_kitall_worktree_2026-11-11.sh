#!/usr/bin/env bash
# Где живёт ветка kit-all в llama-форке: worktree list + занятость ветки.
set -u
for T in "C:/Projects/Strata-3060Ti/llama.cpp" "C:/Projects/Strata-3060Ti/llama-master"; do
  echo "=== $T"
  git -C "$T" worktree list
  echo "--- branch -vv (kit-all/master/bench)"
  git -C "$T" branch -vv --list kit-all master bench-3060ti h2d-hooks-head
  echo "--- can we see kit-all ahead count from here"
  git -C "$T" rev-list --count kit-all..origin/master
  echo
done
