#!/bin/bash
# Конвенция переводов строк в harness/scripts: CR против LF по всем .bat, с датами.
set -u
H=/c/Projects/Strata-3060Ti/harness/scripts
for f in "$H"/*.bat; do
  cr=$(tr -dc '\r' < "$f" | wc -c)
  lf=$(tr -dc '\n' < "$f" | wc -c)
  printf '%-46s CR=%-4s LF=%-4s  %s\n' "$(basename "$f")" "$cr" "$lf" "$(stat -c '%y' "$f" | cut -c1-16)"
done
