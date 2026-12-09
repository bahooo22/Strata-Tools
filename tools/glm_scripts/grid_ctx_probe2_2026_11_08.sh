#!/bin/bash
# Таблицы CTX/CHARS в llama_grid.py (glm — может быть symlink) и наличие окна 110k/122k.
set -u
for f in /c/Projects/Strata-3060Ti/glm/scripts/llama_grid.py \
         "/e/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/llama_grid.py"; do
  echo "== $f =="
  if [ -e "$f" ]; then
    grep -n -E "CTX|CHARS" "$f" | cut -c1-160 | head -14
    echo "-- есть ли 110k/122k --"
    grep -c -E '"(110k|122k)"' "$f"
  else
    echo "нет файла"
  fi
done
ls -ld /c/Projects/Strata-3060Ti/glm 2>/dev/null | cut -c1-90
