#!/bin/sh
# Приёмка пяти изменённых носителей вечера перед возвратом очередей в работу:
# BOM (PowerShell 5.1 читает .ps1 в cp1251 без него), py_compile + selftest переноса осей,
# затем -Check каждой очереди (стенд и GPU не трогаются).
# Вызов: sh check_queues_2026-11-16.sh  (лог: E:/tmp/queues_check.log)
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
L="E:/tmp/queues_check.log"
PY="C:/Program Files/Python314/python.exe"
: > "$L"

sh "$S/fix_bom_2026-11-16.sh" \
    "$S/stand_probe_2026-11-16.ps1" \
    "$S/stand_probe_selftest_2026-11-16.ps1" \
    "$S/start_queues_2026-11-16.ps1" \
    "$S/queue_pids_2026-11-16.ps1" \
    "$S/queue_llama_backfill_2026-11-16.ps1" \
    "$S/queue_needles_rest_2026-11-16.ps1" \
    "$S/queue_tune_llama_2026-11-16.ps1" \
    "$S/queue_tune_strata_rest_2026-11-16.ps1" \
    "$S/queue_code_grid_2026-11-16.ps1" \
    "$S/queue_ladder_rest_2026-11-16.ps1" >> "$L" 2>&1
echo "--- fix_bom rc=$?" >> "$L"

"$PY" -X utf8 -m py_compile "$S/apply_best_2026-11-16.py" >> "$L" 2>&1
echo "--- py_compile apply_best rc=$?" >> "$L"

PYTHONIOENCODING=utf-8 PYTHONUTF8=1 "$PY" -X utf8 "$S/apply_best_2026-11-16.py" --selftest > "E:/tmp/apply_best_selftest.txt" 2>&1
echo "--- apply_best --selftest rc=$?" >> "$L"

# Сухой прогон переноса на живом каталоге: пишет только [DRY]/[AS IS], файлов не трогает.
PYTHONIOENCODING=utf-8 PYTHONUTF8=1 "$PY" -X utf8 "$S/apply_best_2026-11-16.py" --dry-run > "E:/tmp/apply_best_dry.txt" 2>&1
echo "--- apply_best --dry-run rc=$?" >> "$L"

# Общий зонд: контроль-саботаж на фантом занятости (инлайн 0 против дочернего 1 на sentinel)
# и на затирание переменных очереди при точении.
powershell -NoProfile -ExecutionPolicy Bypass -File "$S/stand_probe_selftest_2026-11-16.ps1" > "E:/tmp/probe_selftest.txt" 2>&1
echo "--- stand_probe selftest rc=$?" >> "$L"

for f in queue_llama_backfill queue_tune_llama queue_tune_strata_rest queue_ladder_rest queue_code_grid queue_needles_rest; do
    out="E:/tmp/check_${f}.txt"
    powershell -NoProfile -ExecutionPolicy Bypass -File "$S/${f}_2026-11-16.ps1" -Check > "$out" 2>&1
    echo "--- ${f} -Check rc=$?" >> "$L"
done

# Честное состояние стенда после починки зонда: инлайновый запрос, свой PID исключён.
powershell -NoProfile -ExecutionPolicy Bypass -File "$S/queue_pids_2026-11-16.ps1" > "E:/tmp/qpid_after.txt" 2>&1
echo "--- queue_pids rc=$?" >> "$L"
echo "=== готово ===" >> "$L"
