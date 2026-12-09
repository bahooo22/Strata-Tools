#!/usr/bin/env bash
# Мерка 2: СНАЧАЛА настоящий fetch по имени remote, ПОТОМ счётцы новых коммитов апстрима.
# Только fetch + read-only счётцы. Никаких merge/reset/checkout/pull.
set -u
S="/c/Projects/Strata-3060Ti"

probe() {
  local sub="$1"; shift
  local repo="$S/$sub"
  echo "===== $sub ====="
  if [ ! -e "$repo/.git" ]; then echo "  нет $sub/.git (каталог отсутствует или не репа)"; echo; return; fi
  [ -d "$repo/.git" ] && echo "  тип: обычная репа" || echo "  тип: worktree/submodule (.git-файл)"
  for remote in "$@"; do
    echo "  --- fetch $remote ---"
    git -C "$repo" fetch --prune --progress "$remote" 2>&1 | sed 's/^/      /'
    rc=$?
    echo "      rc(fetch)=$rc"
    git -C "$repo" for-each-ref --format='      %(refname:short) %(objectname:short) %(committerdate:iso8601) up:%(upstream:short)' \
      "refs/remotes/$remote" | head -8
  done
  echo "  HEAD: $(git -C "$repo" rev-parse --short HEAD) ($(git -C "$repo" rev-parse --abbrev-ref HEAD))"
  echo "  FETCH_HEAD mtime: $(date -r "$repo/.git/FETCH_HEAD" '+%Y-%m-%d %H:%M:%S' 2>/dev/null || echo 'нет файла')"
  echo
}

echo "##### каталоги стенда #####"
ls -d "$S"/*/ 2>/dev/null | sed "s|$S/||; s/^/  /"
echo

probe engine upstream origin
probe llama.cpp origin fork
probe unlock upstream origin
probe llama-kit origin 2>/dev/null || true

E="$S/engine"
echo "##### Страта: что нового у апстрима ПОСЛЕ сегодняшнего синка #####"
echo "  tip upstream/main : $(git -C "$E" rev-parse --short upstream/main)  $(git -C "$E" log -1 --format='%cd' --date=iso upstream/main)"
echo "  tip origin/main   : $(git -C "$E" rev-parse --short origin/main)  $(git -C "$E" log -1 --format='%cd' --date=iso origin/main)"
echo "  наш HEAD main     : $(git -C "$E" rev-parse --short main)"
echo "  merge-base main upstream/main : $(git -C "$E" rev-parse --short "$(git -C "$E" merge-base main upstream/main)")"
echo "  upstream/main позже HEAD : $(git -C "$E" rev-list --count HEAD..upstream/main)"
echo "  HEAD позже upstream/main : $(git -C "$E" rev-list --count upstream/main..HEAD)"
echo "  origin/main позже HEAD   : $(git -C "$E" rev-list --count HEAD..origin/main)"
echo "  HEAD позже origin/main   : $(git -C "$E" rev-list --count origin/main..HEAD)"
echo "  новые коммиты апстрима (HEAD..upstream/main):"
git -C "$E" log --format='      %h %cd %s' --date=iso HEAD..upstream/main 2>/dev/null | head -20
echo "  новые коммиты нашего форка в origin (HEAD..origin/main):"
git -C "$E" log --format='      %h %cd %s' --date=iso HEAD..origin/main 2>/dev/null | head -20

L="$S/llama.cpp"
echo
echo "##### llama.cpp: origin/master против нашего пина #####"
echo "  tip origin/master : $(git -C "$L" rev-parse --short origin/master)  $(git -C "$L" log -1 --format='%cd' --date=iso origin/master)"
echo "  merge-base(HEAD, origin/master) : $(git -C "$L" rev-parse --short "$(git -C "$L" merge-base HEAD origin/master)")"
echo "  origin/master позже HEAD : $(git -C "$L" rev-list --count HEAD..origin/master)"
echo "  HEAD позже origin/master : $(git -C "$L" rev-list --count origin/master..HEAD)"
echo "  Kit-ветка llama: список веток"
git -C "$L" branch --format='    %(refname:short) %(objectname:short) %(committerdate:iso8601)' | head -20
