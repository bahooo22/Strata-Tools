#!/usr/bin/env bash
# Мерка по скрипту диагностики этапа F, самотест, прогон в дамп и гейт дампа. Только чтение, без GPU.
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
GLM="E:/eXample/Documents/Source/Github/_work_with_llm/glm"
GATE="$GLM/scripts/gate_artifact.py"
SCRIPT="$GLM/scripts/probe_stageF_2026_11_08.py"
DUMP="$GLM/2026-11-08_session/stage-F-llmfan-160k-probe.txt"

ls -la "$SCRIPT"
wc -l "$SCRIPT"
"$PY" -X utf8 "$GATE" "$SCRIPT" > "$GLM/2026-11-08_session/stage-F-gate-tmp.txt" 2>&1
echo "gate script rc=$?"
tail -n 4 "$GLM/2026-11-08_session/stage-F-gate-tmp.txt"

echo "--- selftest"
"$PY" -X utf8 "$SCRIPT" --selftest
echo "selftest rc=$?"

echo "--- прогон"
"$PY" -X utf8 "$SCRIPT" > "$DUMP" 2>&1
echo "run rc=$?"
cat "$DUMP"
"$PY" -X utf8 "$GATE" "$DUMP" > "$GLM/2026-11-08_session/stage-F-gate-tmp.txt" 2>&1
echo "gate dump rc=$?"
tail -n 6 "$GLM/2026-11-08_session/stage-F-gate-tmp.txt"
