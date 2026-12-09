#!/bin/bash
# Приёмка конфигов очереди 08.11: проверяем пути/окна/гейты до слота GPU.
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
M="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/check_cfg_2026_11_08.py"
CFG="C:/Projects/Strata-3060Ti/harness/config"
"$PY" "$M" \
  "$CFG/strata-heretic-q4km-176k.json" \
  "$CFG/strata-heretic-q4km-192k.json" \
  "$CFG/strata-kat-iq4xs-96k-n8.json" \
  "$CFG/strata-hauhaucs-iq4xs-64k.json" \
  "$CFG/strata-hauhaucs-iq4xs-96k.json" \
  "$CFG/strata-hauhaucs-iq4xs-160k.json" \
  "$CFG/strata-heretic-q4km-96k.json" \
  "$CFG/strata-llmfan-q5-64k.json" \
  "$CFG/strata-llmfan-q5-96k.json" \
  "$CFG/strata-llmfan-q5-128k.json" \
  "$CFG/strata-llmfan-q5-160k.json"
echo "rc_gate=$?"
