#!/usr/bin/env bash
# Штатная мерка затухания prefill на журналах llmfan Q5_K_S (этап F).
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
DECAY="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/llama_pp_decay.py"

"$PY" -X utf8 "$DECAY" \
  /e/tmp/llama-llmfan-q5-96k-p1.log \
  /e/tmp/llama-llmfan-q5-160k-p1.log
echo "decay rc=$?"
