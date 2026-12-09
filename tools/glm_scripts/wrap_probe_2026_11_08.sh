#!/bin/bash
# Найти строки длиннее 112 символов в трёх документах, затронутых шагом.
set -u
P=/c/Projects/Strata-3060Ti
for f in "$P/harness/reports/profiles.md" "$P/docs/measurements/grid-2026-11-08.md" "$P/docs/measurements/grid-2026-11-08.en.md"; do
  echo "== $f =="
  awk '{ if (length($0) > 112) printf "%d (%d): %s\n", NR, length($0), substr($0,1,60) }' "$f"
done
echo "== распределение длины в profiles.md =="
awk '{ L[NR]=length($0) } END { m=0; for (i=1;i<=NR;i++) if (L[i]>m) m=L[i]; printf "max=%d строк=%d\n", m, NR }' "$P/harness/reports/profiles.md"
