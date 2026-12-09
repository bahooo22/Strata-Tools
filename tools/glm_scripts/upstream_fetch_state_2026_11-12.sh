#!/usr/bin/env bash
# Мерка: скачаны ли обновления апстримов из GitHub в локальные репозитории стенда.
# Только fetch (read-only для рабочего дерева) + счётцы. Никаких merge/reset/checkout.
set -u
S="/c/Projects/Strata-3060Ti"

probe() {
  local sub="$1"; shift
  local repo="$S/$sub"
  echo "===== $sub ====="
  if [ ! -d "$repo/.git" ]; then echo "  нет .git — пропуск"; echo; return; fi
  echo "  remote:"
  git -C "$repo" remote -v | sed 's/^/    /'
  echo "  HEAD: $(git -C "$repo" rev-parse --short HEAD)  ($(git -C "$repo" rev-parse --abbrev-ref HEAD))"
  for ref in "$@"; do
    git -C "$repo" fetch --prune "$ref" 2>&1 | sed 's/^/    fetch: /'
    rc=$?
    local tip
    tip="$(git -C "$repo" rev-parse --short "$ref" 2>/dev/null)"
    if [ -z "$tip" ]; then
      echo "    $ref: нет такой ссылки"
      continue
    fi
    local ahead behind mb
    ahead="$(git -C "$repo" rev-list --count HEAD..$ref 2>/dev/null)"
    behind="$(git -C "$repo" rev-list --count $ref..HEAD 2>/dev/null)"
    mb="$(git -C "$repo" merge-base HEAD $ref 2>/dev/null)"
    echo "    $ref tip=$tip rc=$rc"
    echo "      позже HEAD (их новые): $ahead    |    наших позже $ref: $behind"
    echo "      merge-base: $(git -C "$repo" rev-parse --short "$mb" 2>/dev/null)"
    echo "      tip-date:  $(git -C "$repo" log -1 --format='%cd %s' --date=iso "$ref" | cut -c1-90)"
  done
  echo "  FETCH_HEAD mtime: $(date -r "$repo/.git/FETCH_HEAD" '+%Y-%m-%d %H:%M' 2>/dev/null || echo 'нет файла')"
  echo
}

probe engine upstream/main origin/main
probe llama-kit origin/master
probe llama.cpp origin/master
probe unlock origin/main

echo "===== harness (локальный, без origin) ====="
git -C "$S/harness" remote -v | sed 's/^/    /'
echo "  HEAD: $(git -C "$S/harness" rev-parse --short HEAD)  ($(git -C "$S/harness" rev-parse --abbrev-ref HEAD))"
echo "  незакоммиченное: $(git -C "$S/harness" status --porcelain | wc -l) записей"
echo
echo "===== локальные ветки Страты против upstream/main ====="
E="$S/engine"
echo "  ветки:"; git -C "$E" branch --format='    %(refname:short) %(objectname:short)' | head -20
echo "  tags последнего синка:"
git -C "$E" tag --list | tail -12 | sed 's/^/    /'
echo "  reflog HEAD за сегодня:"
git -C "$E" reflog -12 --date=iso --format='    %gd %gD %cd %gs' | head -12
