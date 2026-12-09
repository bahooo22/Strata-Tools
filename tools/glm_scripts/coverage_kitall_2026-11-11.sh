#!/usr/bin/env bash
# Снимаем факты для гейта покрытия kit-all: по каждому go-набору — сколько коммитов,
# какие файлы они тронули (против базы ветки) и есть ли эти файлы в дереве kit-all
# теми же байтами. Read-only, git-операции только на чтение.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
E='C:/Projects/Strata-3060Ti/engine'
OUT='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session/coverage-kitall-2026-11-11.txt'
: > "$OUT"
{
  echo "########## A. ветки и их состояние против kit-all"
  git -C "$E" for-each-ref --format='%(refname:short) %(committerdate:short) %(objectname:short)' refs/heads \
    | sort
  echo
  echo "########## B. ancestry: что уже предок kit-all"
  for br in fa-mma q4k-down-experts q36-oom-diagnostics pr-serve-oom-mib gdn-step0 all-build-2026-11-09; do
    if git -C "$E" merge-base --is-ancestor "$br" kit-all 2>/dev/null; then echo "предок:   $br"
    else echo "НЕ предок: $br"; fi
  done
  echo
  echo "########## C. по каждой НЕпредковой ветке: файлы против merge-base с kit-all"
  for br in fa-mma q4k-down-experts q36-oom-diagnostics pr-serve-oom-mib gdn-step0 all-build-2026-11-09; do
    git -C "$E" merge-base --is-ancestor "$br" kit-all 2>/dev/null && continue
    base=$(git -C "$E" merge-base "$br" kit-all 2>/dev/null)
    echo "--- $br (база ${base:-нет}), коммитов вне kit-all: $(git -C "$E" rev-list --count "$br" --not kit-all)"
    git -C "$E" log --format='  %h %s' "$br" --not kit-all | head -n 12
    echo "  файлы, тронутые веткой от своей базы:"
    git -C "$E" diff --name-only "$base" "$br" 2>/dev/null | sed 's/^/    /' | head -n 20
    echo "  те же файлы, отличающиеся в дереве kit-all от дерева ветки:"
    git -C "$E" diff --name-only "$br" kit-all -- $(git -C "$E" diff --name-only "$base" "$br" 2>/dev/null | tr '\n' ' ') 2>/dev/null | sed 's/^/    /'
  done
  echo
  echo "########## D. маркерные символы в дереве kit-all (git grep по коммиту)"
  for sym in gdn_scan STRATA_Q36_DUMP_STATE super_chunk fa_mma flash_attn vram_reserve_mib start_failure_hint; do
    n=$(git -C "$E" grep -c -I "$sym" kit-all 2>/dev/null | wc -l)
    echo "  $sym: файлов с совпадением в kit-all = $n"
  done
} >> "$OUT" 2>&1
echo "готово: $OUT"
