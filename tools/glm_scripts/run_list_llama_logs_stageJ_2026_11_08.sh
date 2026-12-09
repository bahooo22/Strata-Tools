#!/usr/bin/env bash
# Инвентарь llama-журналов E:\tmp для этапа J: скрипт -> мерка -> прогон -> мерка дампа.
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
GATE="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/gate_artifact.py"
SRC="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/list_llama_logs_stageJ_2026_11_08.py"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session/stage-J-log-inventory.txt"

echo "--- гейт скрипта ---"
"$PY" -X utf8 "$GATE" "$SRC"
echo "gate script rc=$?"

echo "--- прогон ---"
"$PY" -X utf8 "$SRC" > "$OUT" 2>&1
echo "run rc=$?"

echo "--- гейт дампа ---"
"$PY" -X utf8 "$GATE" "$OUT"
echo "gate dump rc=$?"
ls -la "$OUT"
