#!/bin/bash
# Все места в документах, где -ub трактуется как различие состояний (перед правкой).
D="C:/Projects/Strata-3060Ti/docs/measurements"
H="C:/Projects/Strata-3060Ti/harness/reports"
for f in "$D/grid-2026-11-08.md" "$D/grid-2026-11-08.en.md" "$H/profiles.md"; do
  echo "===== $(basename "$f")"
  grep -n -- "-ub" "$f"
  echo "rc=$?"
done
