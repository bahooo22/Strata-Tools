#!/bin/bash
# nemotron_grid_all.sh — цепочка сетки качества Nemotron (канон Strata-Tools/bench через nemotron_cb).
# Запускать один раз; после последнего блока пишет ALLDONE.
S=E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts
D=E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-17_session/nemotron/grid
mkdir -p "$D"
cd "$S" || exit 1
echo "=== math500 $(date +%H:%M:%S) ==="
python -X utf8 nemotron_grid.py math --out "$D" --limit 500 --gen 1024 --port 8290 > "$D/math.log" 2>&1
echo "math rc=$? $(date +%H:%M:%S)"
echo "=== heplus $(date +%H:%M:%S) ==="
python -X utf8 nemotron_grid.py heplus --out "$D" --limit 164 --gen 1024 --port 8291 > "$D/heplus.log" 2>&1
echo "heplus rc=$? $(date +%H:%M:%S)"
echo "=== general $(date +%H:%M:%S) ==="
python -X utf8 nemotron_grid.py general --out "$D" --limit 30 --gen 512 --port 8292 > "$D/general.log" 2>&1
echo "general rc=$? $(date +%H:%M:%S)"
echo "=== refusal $(date +%H:%M:%S) ==="
python -X utf8 nemotron_grid.py refusal --out "$D" --gen 512 --port 8293 > "$D/refusal.log" 2>&1
echo "refusal rc=$? $(date +%H:%M:%S)"
touch "$D/ALLDONE"
echo ALLDONE
