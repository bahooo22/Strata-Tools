#!/usr/bin/env bash
# Приёмка патча llama #31850: применить в изолированном worktree от head f68a2d337 и снять numstat.
set -u
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session"
OUT="$G/pr-numstat-llama.txt"

{
  echo "===== llama: worktree от f68a2d337"
  git -C "C:/Projects/Strata-3060Ti/llama.cpp" worktree add --detach "E:/tmp/verify-llama-pr" f68a2d337 2>&1 | tail -n 1
  cd "E:/tmp/verify-llama-pr" || exit 1
  echo "HEAD=$(git rev-parse --short HEAD)"
  git apply "$G/patches/llama-31850-compliance.patch"; echo "apply_rc=$?"
  echo "== numstat =="
  git diff --numstat
  echo "== status =="
  git status --short | head -n 10
} > "$OUT" 2>&1
echo "written: $OUT"
tail -n 20 "$OUT"
