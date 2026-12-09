#!/usr/bin/env bash
# Префлайт перед пушем: грязные деревья, трекинг всех веток, расход с форком, список того, что не доехало.
# Только чтение. Ничего не меняет.
set -u
S="/c/Projects/Strata-3060Ti"

repo_state() {
  local sub="$1"; local remote="$2"
  local R="$S/$sub"
  echo "##### $sub (remote для пуша: $remote) #####"
  echo "  HEAD: $(git -C "$R" rev-parse --short HEAD)  ветка: $(git -C "$R" rev-parse --abbrev-ref HEAD)"
  echo "  dirty записей: $(git -C "$R" status --porcelain | wc -l)"
  git -C "$R" status --porcelain | head -10 | sed 's/^/      /'
  echo "  незакоммиченные untracked в src/ или harness/config (важно для патчей):"
  git -C "$R" status --porcelain --untracked-files=all 2>/dev/null | grep '^??' | head -8 | sed 's/^/      /'
  echo "  ветки -> upstream / расход:"
  git -C "$R" for-each-ref --format='      %(refname:short) | up=%(upstream:short) | track=%(upstream:track) | %(objectname:short)' refs/heads 2>/dev/null | head -30
  echo "  все локальные ветки против $remote (сво/чужих):"
  for b in $(git -C "$R" for-each-ref --format='%(refname:short)' refs/heads); do
    local their="$remote/$b"
    if git -C "$R" rev-parse --verify -q "$their" >/dev/null; then
      echo "      $b : у нас $(git -C "$R" rev-list --count $their..$b), у них $(git -C "$R" rev-list --count $b..$their)"
    else
      echo "      $b : в $remote ветки нет (локальная)"
    fi
  done
  echo
}

repo_state engine origin
repo_state llama.cpp fork
repo_state harness origin 2>/dev/null | head -12
repo_state unlock origin

echo "##### Страта: что именно не доехало в форк (по файлам) #####"
git -C "$S/engine" log --format='  %h %cd %s' --date=short origin/main..HEAD

echo
echo "##### Страта: их уникальные изменения сверх upstream/main #####"
echo "  diff upstream/main -> origin/main (это то, что форк добавил сам):"
git -C "$S/engine" diff --numstat upstream/main origin/main | head -20
echo "  всего файлов: $(git -C "$S/engine" diff --name-only upstream/main origin/main | wc -l)"

echo
echo "##### llama.cpp: расход bench-3060ti и kit-all-sync с форком #####"
L="$S/llama.cpp"
for b in bench-3060ti kit-all-sync kit-all; do
  echo "  $b:"
  echo "      fork/$b есть? $(git -C "$L" rev-parse --verify -q fork/$b >/dev/null && echo ДА || echo НЕТ)"
  git -C "$L" log --format='        %h %cd %s' --date=short origin/master.."$b" | head -20
done

echo
echo "##### worktree llama-kit #####"
git -C "$S/llama.cpp" worktree list | sed 's/^/  /'
