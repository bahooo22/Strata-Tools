#!/usr/bin/env bash
# Сводная немедленная мерка по всем файлам этапа J: скрипты, дамп геометрии, инвентарь журналов, план.
# Только чтение файлов, без GPU и без сборки.
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
GLM="E:/eXample/Documents/Source/Github/_work_with_llm/glm"
GATE="$GLM/scripts/gate_artifact.py"

for f in \
  "$GLM/scripts/list_llama_logs_stageJ_2026_11_08.py" \
  "$GLM/scripts/run_list_llama_logs_stageJ_2026_11_08.sh" \
  "$GLM/scripts/gate_stageJ_inventory_2026_11_08.sh" \
  "$GLM/scripts/gate_stageJ_plan_2026_11_08.sh" \
  "$GLM/scripts/gate_stageJ_plan_full_2026_11_08.sh" \
  "$GLM/scripts/gate_stageJ_all_2026_11_08.sh" \
  "$GLM/2026-11-08_session/stage-J-kv-geometry.txt" \
  "$GLM/2026-11-08_session/stage-J-log-inventory.txt" \
  "$GLM/2026-11-08_session/stage-J-plan-heretic-llama-boundary.md"
do
  ls -la "$f"
  wc -l "$f"
  "$PY" -X utf8 "$GATE" "$f" > "$GLM/2026-11-08_session/stage-J-gate-tmp.txt" 2>&1
  echo "gate rc=$? by $(basename "$f")"
  tail -n 3 "$GLM/2026-11-08_session/stage-J-gate-tmp.txt"
done
