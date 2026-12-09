#!/bin/bash
# Номер строки ручной записи profiles.md в docs/manifest.js.
set -u
grep -n -F "harness/reports/profiles.md" /c/Projects/Strata-3060Ti/docs/manifest.js | cut -c1-120
echo "== проверка тела llama_grid.py: есть ли --batch =="
grep -n -F '"--batch"' /e/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/llama_grid.py | cut -c1-100
