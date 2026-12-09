#!/bin/bash
# Сигнатура предельной скорости для здоровых прогонов Q5_K_S 07.11 (80k и 128k).
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
"$PY" -X utf8 "E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/llama_pp_decay.py" \
  "E:/tmp/llama-heretic-80k.log" "E:/tmp/llama-heretic-128k.log" 2>&1
echo "rc_decay=$?"
