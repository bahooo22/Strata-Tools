#!/bin/bash
# Контроль утечек по артефактам этого хода: проза (отчёт + память) и скрипты-носители.
LC='E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py'
G='E:/eXample/Documents/Source/Github/_work_with_llm/glm'
P='C:/Users/eXample/.qoder/projects/E--eXample-Documents-Source-Github-Fork-gpu-unlock/memory'
U='C:/Users/eXample/.qoder/memory'
echo '=== проза: отчёт + память ==='
python -X utf8 "$LC" --prose \
  "$G/2026-11-16_session/report-sync-2026-11-16.md" \
  "$P/strata-kit-ci-automation.md" \
  "$U/cross-dialog-coordination.md"
r1=$?
echo "проза rc=$r1"
echo '=== скрипты, созданные в этом ходе ==='
python -X utf8 "$LC" \
  "$G/scripts/sync1800_commit_textgate_2026-11-16.sh" \
  "$G/scripts/sync1801_commit_now_2026-11-16.sh" \
  "$G/scripts/sync1802_pushverify_buildcheck_2026-11-16.ps1" \
  "$G/scripts/sync1803_build_alive_2026-11-16.ps1" \
  "$G/scripts/sync1805_model_preflight_2026-11-16.ps1"
r2=$?
echo "скрипты rc=$r2"
echo "=== ИТОГ: проза=$r1 скрипты=$r2 ==="
