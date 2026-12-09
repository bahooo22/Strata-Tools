#!/usr/bin/env bash
# Префлайт перед пушом: что именно уйдёт на GitHub. Ничего не отправляется - только чтение.
set -u
E="C:/Projects/Strata-3060Ti/engine"
L="C:/Projects/Strata-3060Ti/llama.cpp"

for pair in "engine|$E|main" "llama.cpp|$L|bench-3060ti"; do
  name=${pair%%|*}; rest=${pair#*|}; dir=${rest%%|*}; br=${rest#*|}
  echo "=== $name ($dir, ветка $br) ==="
  git -C "$dir" fetch --quiet origin "$br" 2>&1 | tail -n 2
  echo "status: $(git -C "$dir" status -sb | head -n 1)"
  echo "коммитов вперёд: $(git -C "$dir" rev-list --count origin/$br..$br 2>/dev/null)"
  echo "коммитов назад:  $(git -C "$dir" rev-list --count $br..origin/$br 2>/dev/null)"
  echo "что уйдёт:"
  git -C "$dir" log --oneline "origin/$br..$br" 2>/dev/null | head -n 10
  echo "файлы:"
  git -C "$dir" diff --stat "origin/$br...$br" 2>/dev/null | tail -n 8
  echo
done
