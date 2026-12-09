#!/usr/bin/env bash
# Немедленная мерка по артефакту этапа J: размер, строки, гейт артефакта (CJK/гомоглифы/склейки + leakcheck).
# Только чтение файлов, без GPU и без сборки.
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
GLM="E:/eXample/Documents/Source/Github/_work_with_llm/glm"
GATE="$GLM/scripts/gate_artifact.py"
ART="$GLM/2026-11-08_session/stage-J-plan-heretic-llama-boundary.md"

ls -la "$ART"
wc -l "$ART"
"$PY" -X utf8 "$GATE" "$ART"
echo "gate rc=$?"
