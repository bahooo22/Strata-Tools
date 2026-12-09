#!/usr/bin/env bash
# Пересборка llama-движка комплекта после мержа 3 коммитов апстрима.
# Ветки kit-all/kit-all-sync должны указывать на один мерж-коммит: pack берёт llama-kit/build-kit.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1

R='C:/Projects/Strata-3060Ti'
LOG="$R/dist/gpu-infer-kit-measures/build-llama-resync.log"

echo "=== point kit-all at the merge commit"
git -C "$R/llama.cpp" branch -f kit-all kit-all-sync
echo "kit-all      -> $(git -C "$R/llama.cpp" rev-parse --short kit-all)"
echo "kit-all-sync -> $(git -C "$R/llama.cpp" rev-parse --short kit-all-sync)"
echo "backup tags  : $(git -C "$R/llama.cpp" tag --list 'backup-kit*20261111b' | tr '\n' ' ')"

mkdir -p "$R/dist/gpu-infer-kit-measures"

echo
echo "=== build: engines=llama, arch 86;89;120, warm build-kit"
pwsh -NoProfile -ExecutionPolicy Bypass -File "$R/harness/scripts/build_kit.ps1" \
  -Engines llama \
  -Arch "86;89;120" \
  -LlamaSrc "$R/llama-kit" \
  -LlamaBuildDir "$R/llama-kit/build-kit" \
  -Out "$R/dist/gpu-infer-kit-measures" 2>&1 | tee "$LOG"
rc=${PIPESTATUS[0]}
echo "  build rc=$rc"
exit $rc
