#!/bin/bash
# Свежий срез живого 160k-прогона llama Q5_K_S + проверка, жив ли прогон.
echo "== журнал 160k =="
ls -la E:/tmp/llama-llmfan-q5-160k-p1.log 2>/dev/null
date '+сейчас %H:%M:%S'
echo
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
"$PY" -X utf8 "E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/llama_pp_decay.py" \
  "E:/tmp/llama-llmfan-q5-160k-p1.log" 2>&1
echo "rc_decay=$?"
echo
echo "== последние 3 строки print_timing =="
grep 'prompt processing' "E:/tmp/llama-llmfan-q5-160k-p1.log" | tail -3
echo
echo "== процесс llama-server =="
tasklist //FI "IMAGENAME eq llama-server.exe" 2>&1 | head -5
