#!/usr/bin/env bash
# Немедленная мерка этапа J: сам скрипт и артефакт-план. Размер, строки, гейт (CJK/гомоглифы/склейки + leakcheck).
# Только чтение файлов, без GPU и без сборки.
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
GLM="E:/eXample/Documents/Source/Github/_work_with_llm/glm"
GATE="$GLM/scripts/gate_artifact.py"
SELF="$GLM/scripts/gate_stageJ_plan_full_2026_11_08.sh"
ART="$GLM/2026-11-08_session/stage-J-plan-heretic-llama-boundary.md"

ls -la "$SELF" "$ART"
wc -l "$SELF" "$ART"
"$PY" -X utf8 "$GATE" "$SELF"
echo "gate self rc=$?"
"$PY" -X utf8 "$GATE" "$ART"
echo "gate artifact rc=$?"
