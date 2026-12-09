#!/usr/bin/env bash
# Немедленная мерка для пары скриптов этапа J (инвентарь журналов), затем прогон раннера.
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
GATE="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/gate_artifact.py"
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"

echo "--- мерка list_llama_logs_stageJ_2026_11_08.py ---"
"$PY" -X utf8 "$GATE" "$S/list_llama_logs_stageJ_2026_11_08.py"
echo "rc1=$?"
echo "--- мерка run_list_llama_logs_stageJ_2026_11_08.sh ---"
"$PY" -X utf8 "$GATE" "$S/run_list_llama_logs_stageJ_2026_11_08.sh"
echo "rc2=$?"
echo "--- прогон раннера ---"
bash "$S/run_list_llama_logs_stageJ_2026_11_08.sh"
echo "rc3=$?"
