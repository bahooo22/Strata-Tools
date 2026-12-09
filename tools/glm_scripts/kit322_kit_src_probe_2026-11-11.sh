#!/usr/bin/env bash
# Какое дерево llama — источник сборки комплекта, и совпадают ли kit-all / kit-all-sync.
set -u
KIT='C:/Projects/Strata-3060Ti/llama-kit'
echo "=== llama-kit status"
git -C "$KIT" status -sb | head -5
echo
echo "=== refs"
for r in kit-all kit-all-sync; do
  echo "$r -> $(git -C 'C:/Projects/Strata-3060Ti/llama.cpp' rev-parse --short "$r")"
done
echo "kit-all..kit-all-sync = $(git -C 'C:/Projects/Strata-3060Ti/llama.cpp' rev-list --count kit-all..kit-all-sync)"
echo "kit-all-sync..kit-all = $(git -C 'C:/Projects/Strata-3060Ti/llama.cpp' rev-list --count kit-all-sync..kit-all)"
echo
echo "=== build/pack scripts: what llama tree they use"
grep -rn "llama-kit\|GgmlDir\|LlamaSrc\|llama-3cf" "C:/Projects/Strata-3060Ti/harness/scripts/build_kit.ps1" \
  "C:/Projects/Strata-3060Ti/harness/scripts/pack_kit.ps1" 2>/dev/null | head -30
echo
echo "=== build dirs inside llama-kit"
ls -d "$KIT"/build* 2>/dev/null
echo
echo "=== last 3 commits of the checked-out branch"
git -C "$KIT" log -3 --format='%h %ad %s' --date=short
