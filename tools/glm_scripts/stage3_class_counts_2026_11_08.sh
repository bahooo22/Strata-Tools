#!/usr/bin/env bash
# Счётчики строк/байтов после правки §4 + запись этих файлов в docs/manifest.js
set -u
D=/c/Projects/Strata-3060Ti/docs/measurements
for f in grid-2026-11-08.md grid-2026-11-08.en.md; do
  printf '%s: lines=%s bytes=%s\n' "$f" "$(wc -l < "$D/$f")" "$(wc -c < "$D/$f")"
done
echo "===== записи в manifest.js ====="
grep -n 'grid-2026-11-08' /c/Projects/Strata-3060Ti/docs/manifest.js | cut -c1-260
