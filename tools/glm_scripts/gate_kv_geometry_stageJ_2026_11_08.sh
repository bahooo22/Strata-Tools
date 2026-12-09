#!/usr/bin/env bash
# Мерка геометрии KV по заголовку GGUF heretic Q4_K_M: гейт по скрипту, selftest, основной вывод
# в дамп, затем немедленный гейт по дампу. Только чтение файла с диска, без GPU и без сборки.
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
GLM="E:/eXample/Documents/Source/Github/_work_with_llm/glm"
GATE="$GLM/scripts/gate_artifact.py"
SCRIPT="$GLM/scripts/gguf_kv_geometry_2026_11_08.py"
DUMP="$GLM/2026-11-08_session/stage-J-kv-geometry.txt"

ls -la "$SCRIPT"
"$PY" -X utf8 "$GATE" "$SCRIPT"
echo "gate script rc=$?"

echo "--- selftest"
"$PY" -X utf8 "$SCRIPT" --selftest
echo "selftest rc=$?"

echo "--- основной прогон"
"$PY" -X utf8 "$SCRIPT" > "$DUMP" 2>&1
echo "run rc=$?"
cat "$DUMP"
"$PY" -X utf8 "$GATE" "$DUMP"
echo "gate dump rc=$?"
