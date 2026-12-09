#!/usr/bin/env bash
# Гейт этапа J: сперва мерка по самому раннеру, затем прогон мерки по журналам и
# немедленная мерка по полученному дампу. Утечки меряются каноническим gate_artifact.py
# (свой класс CJK/гомоглифов/склеек + leakcheck --prose + саботаж-контроль).
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
GLM="E:/eXample/Documents/Source/Github/_work_with_llm/glm"
GATE="$GLM/scripts/gate_artifact.py"
RUNNER="$GLM/scripts/run_pp_decay_heretic_2026_11_08.sh"
PROBE="$GLM/2026-11-08_session/stage-J-log-probe.txt"

echo "--- ls -la"
ls -la "$RUNNER"

echo "--- гейт по раннеру"
"$PY" -X utf8 "$GATE" "$RUNNER"
echo "gate runner rc=$?"

echo "--- прогон мерки по журналам"
bash "$RUNNER"
echo "runner rc=$?"

if [ -e "$PROBE" ]; then
  echo "--- гейт по дампу журналов"
  "$PY" -X utf8 "$GATE" "$PROBE"
  echo "gate probe rc=$?"
fi
