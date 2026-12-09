#!/usr/bin/env bash
# Гейт PR #31850: ctest -L main и отдельно test-cuda-upload-stream, затем тест «падает до фикса».
set -u
BUILD="E:/tmp/verify-llama-pr/build"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session"
CTEST="C:/Projects/Strata-3060Ti/engine/.venv/Lib/site-packages/cmake/data/bin/ctest.exe"
OUT="$G/pr-ctest-results.txt"

{
  echo "== ctest -N =="
  "$CTEST" --test-dir "$BUILD" -N 2>&1 | tail -n 5
  echo "== ctest -L main =="
  "$CTEST" --test-dir "$BUILD" -L main --output-on-failure 2>&1 | tail -n 25
  echo "main_rc=$?"
  echo "== ctest -R test-cuda-upload-stream =="
  "$CTEST" --test-dir "$BUILD" -R test-cuda-upload-stream --output-on-failure 2>&1 | tail -n 25
  echo "single_rc=$?"
} > "$OUT" 2>&1
echo "written: $OUT"
grep -E "tests passed|tests failed|main_rc|single_rc|No tests|Test #" "$OUT" | tail -n 15
