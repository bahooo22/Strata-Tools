#!/bin/bash
# Найти llama_grid.py и распечатать его таблицы CTX/CHARS.
set -u
F=$(find /c/Projects/Strata-3060Ti -maxdepth 3 -name "llama_grid.py" 2>/dev/null)
echo "найдено: $F"
for f in $F; do
  echo "== $f =="
  grep -n -E "CTX|CHARS" "$f" | cut -c1-150 | head -30
done
