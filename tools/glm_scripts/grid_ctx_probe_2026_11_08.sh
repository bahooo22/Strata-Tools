#!/bin/bash
# Таблицы CTX/CHARS в llama_grid.py: какие окна клиент действительно знает.
set -u
P=/c/Projects/Strata-3060Ti
F=$(ls "$P"/harness/scripts/llama_grid.py "$P"/glm/scripts/llama_grid.py 2>/dev/null | head -2)
echo "файлы: $F"
for f in $F; do
  echo "== $f =="
  grep -n -A14 -E "^CTX|^CHARS|CTX =|CHARS =" "$f" | cut -c1-120
done
