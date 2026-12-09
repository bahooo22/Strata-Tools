#!/usr/bin/env bash
# Полный вывод гейта по дампу этапа F (без усечения) — чтобы увидеть конкретные находки.
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
GLM="E:/eXample/Documents/Source/Github/_work_with_llm/glm"
GATE="$GLM/scripts/gate_artifact.py"
DUMP="$GLM/2026-11-08_session/stage-F-llmfan-160k-probe.txt"

"$PY" -X utf8 "$GATE" "$DUMP"
echo "gate dump rc=$?"
