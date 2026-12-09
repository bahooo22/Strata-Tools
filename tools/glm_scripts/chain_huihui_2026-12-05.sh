#!/bin/sh
# chain_huihui_2026-12-05.sh - ждёт heretic-humaneval-summary.json (макс 65 мин), затем гоняет Huihui HumanEval.
set -u
EV="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-05_session/upstream-merge-71/q4cmp/evals"
SUM="$EV/heretic-humaneval-summary.json"
DEAD=$(( $(date +%s) + 3900 ))
while [ ! -f "$SUM" ] && [ "$(date +%s)" -lt "$DEAD" ]; do sleep 60; done
if [ ! -f "$SUM" ]; then echo NO_HERETIC_SUMMARY; exit 3; fi
while tasklist //FI "IMAGENAME eq strata.exe" 2>/dev/null | grep -q strata.exe; do sleep 15; done
sleep 10
python -X utf8 "E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/q36_humaneval_2026-12-05.py" \
  --model huihui --out "$EV"
rc=$?
echo "huihui rc=$rc"
exit $rc
