#!/bin/bash
# Запуск инвентаря CJK/смешанных слов по docs (08.11) на каноническом .venv.
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
"$PY" -X utf8 "E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/inventory_cjk_mixed_docs_2026_11_08.py"
echo "rc=$?"
