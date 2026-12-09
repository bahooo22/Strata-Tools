#!/bin/bash
# Как названо загрязнение прогона в документах шага (RU/EN/profiles).
set -u
P=/c/Projects/Strata-3060Ti
for f in "$P/harness/reports/profiles.md" "$P/docs/measurements/grid-2026-11-08.md" "$P/docs/measurements/grid-2026-11-08.en.md"; do
  echo "== $(basename "$f") =="
  grep -n -i -E "contamin|загрязн" "$f" | cut -c1-150
done
