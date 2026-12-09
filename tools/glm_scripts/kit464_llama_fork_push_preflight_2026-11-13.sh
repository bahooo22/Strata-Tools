#!/usr/bin/env bash
# Префлайт пуша по правильному remote: в клоне llama.cpp origin = апстрим ggml-org,
# форк владельца = fork. Пуш в origin физически невозможен и не планируется.
set -u
L="C:/Projects/Strata-3060Ti/llama.cpp"
git -C "$L" fetch --quiet fork 2>&1 | tail -n 1
for br in bench-3060ti master kit-all-sync; do
  echo "=== $br ==="
  if git -C "$L" show-ref --verify --quiet "refs/remotes/fork/$br"; then
    echo "вперёд против fork/$br: $(git -C "$L" rev-list --count "fork/$br..$br")"
    echo "назад  против fork/$br: $(git -C "$L" rev-list --count "$br..fork/$br")"
    git -C "$L" log --oneline "-n" 5 "fork/$br..$br"
  else
    echo "на fork ветки $br нет - пуш создал бы новую публичную ветку"
    echo "коммитов сверх fork/master: $(git -C "$L" rev-list --count "fork/master..$br" 2>/dev/null)"
  fi
  echo
done
echo "=== форк: что уже опубликовано (наши имена) ==="
git -C "$L" ls-remote --heads fork 2>&1 | grep -E "kit|bench" | head -n 10
