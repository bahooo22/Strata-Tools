#!/usr/bin/env bash
# Приёмка БЕЗ СТЕНДА двух носителей, которые шаг 6 всё равно обязан прогнать: сводка
# (grid16_summary) и кодовая мера (code_exec). Смысл: пока сборка держит GPU, проверить,
# что таблица пяти колонок строится и что кодовая мера считает автотесты, а не выдумывает
# число. Живые точки отсюда не снимаются - только контроль формата и пробелы в мере.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1

PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
[ -x "$PY" ] || PY=python
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
SESSION="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-16_session"
OUT="$SESSION/verify-offline-carriers.log"
ART="$SESSION/grid16-2026-11-16.jsonl"

: > "$OUT"
say() { printf '%s\n' "$*" | tee -a "$OUT"; }

rc_comp=0; rc_grid=0; rc_sum=0; rc_code=0; rc_eng=0; rc_ab=0; rc_live=0; rc_win=0; rc_sbd=0

for f in "$S/grid16_run_2026-11-16.py" "$S/grid16_summary_2026-11-16.py" "$S/code_exec_2026-11-16.py" "$S/engine_compare_2026-11-16.py" "$S/apply_best_2026-11-16.py" "$S/best_provenance_2026-11-16.py" "$S/dirty_since_1400_2026-11-16.py" "$S/set_build_dir_2026-11-16.py"; do
  "$PY" -m py_compile "$f" 2>&1 | tee -a "$OUT"
  rc=${PIPESTATUS[0]}
  say "py_compile rc=$rc  $f"
  [ $rc -ne 0 ] && rc_comp=1
done

say ""
say "=== selftest носителя сетки (GRID_TAGS, окно компиляции, пороги ступени) ==="
"$PY" -X utf8 "$S/grid16_run_2026-11-16.py" --selftest 2>&1 | tail -20 | tee -a "$OUT"
rc_grid=${PIPESTATUS[0]}
say "selftest носителя: rc=$rc_grid"

say ""
say "=== selftest сводки ==="
"$PY" -X utf8 "$S/grid16_summary_2026-11-16.py" --selftest 2>&1 | tee -a "$OUT"
rc_sum=${PIPESTATUS[0]}
say "selftest сводки: rc=$rc_sum"

say ""
say "=== selftest кодовой меры (автотесты считаются настоящим раннером) ==="
"$PY" -X utf8 "$S/code_exec_2026-11-16.py" --selftest 2>&1 | tail -40 | tee -a "$OUT"
rc_code=${PIPESTATUS[0]}
say "selftest кодовой меры: rc=$rc_code"

say ""
say "=== selftest мерки сравнения сборок (префлайт занятости, чередование, медиана) ==="
"$PY" -X utf8 "$S/engine_compare_2026-11-16.py" --selftest 2>&1 | tail -12 | tee -a "$OUT"
rc_eng=${PIPESTATUS[0]}
say "selftest сравнения сборок: rc=$rc_eng"

say ""
say "=== selftest переноса осей победителя (provenance по грязи) ==="
"$PY" -X utf8 "$S/apply_best_2026-11-16.py" --selftest 2>&1 | tail -12 | tee -a "$OUT"
rc_ab=${PIPESTATUS[0]}
say "selftest apply_best: rc=$rc_ab"

say ""
say "=== selftest меры грязного окна (разбор границ, дозапись без дублей, саботаж) ==="
"$PY" -X utf8 "$S/dirty_since_1400_2026-11-16.py" --selftest 2>&1 | tee -a "$OUT"
rc_win=${PIPESTATUS[0]}
say "selftest dirty_since: rc=$rc_win"

say ""
say "=== действующие окна компиляции (факт, из которого считается грязь) ==="
"$PY" -X utf8 "$S/dirty_since_1400_2026-11-16.py" --show-windows 2>&1 | tee -a "$OUT"
rc_windows=${PIPESTATUS[0]}
say "show-windows: rc=$rc_windows"

say ""
say "=== selftest provenance осей победителя (грязь/не доказан, рабочий профиль против следа лесенки) ==="
"$PY" -X utf8 "$S/best_provenance_2026-11-16.py" --selftest 2>&1 | tail -3 | tee -a "$OUT"
rc_bp=${PIPESTATUS[0]}
say "selftest best_provenance: rc=$rc_bp"

say ""
say "=== live best_provenance (только чтение профилей; rc=1 - находка, не поломка меры) ==="
"$PY" -X utf8 "$S/best_provenance_2026-11-16.py" 2>&1 | tail -4 | tee -a "$OUT"
rc_bplive=${PIPESTATUS[0]}
say "best_provenance live: rc=$rc_bplive (0 - чисто, 1 - оси под вопросом, 2 - проверка не состоялась)"

say ""
say "=== живая сводка по имеющемуся артефакту (только чтение JSONL) ==="
"$PY" -X utf8 "$S/grid16_summary_2026-11-16.py" 2>&1 | tee -a "$OUT"
rc_live=${PIPESTATUS[0]}
say "сводка: rc=$rc_live, записей в артефакте: $(grep -c . "$ART")"

say ""
say "=== selftest переключателя сборок + что носитель видит сейчас (файл build-dir.txt) ==="
"$PY" -X utf8 "$S/set_build_dir_2026-11-16.py" --selftest 2>&1 | tail -3 | tee -a "$OUT"
rc_sbd=${PIPESTATUS[0]}
say "selftest set_build_dir: rc=$rc_sbd"
"$PY" -X utf8 "$S/set_build_dir_2026-11-16.py" --show 2>&1 | tee -a "$OUT"
rc_show=${PIPESTATUS[0]}
say "show: rc=$rc_show"

say ""
say "=== ВЕРДИКТ: rc_compile=$rc_comp rc_grid_selftest=$rc_grid rc_summary_selftest=$rc_sum rc_code_selftest=$rc_code rc_engine_compare_selftest=$rc_eng rc_apply_best_selftest=$rc_ab rc_window_selftest=$rc_win rc_show_windows=$rc_windows rc_summary_live=$rc_live rc_best_prov_selftest=$rc_bp rc_best_prov_live=$rc_bplive rc_set_build=$rc_sbd rc_show_build=$rc_show ==="
for rc in $rc_comp $rc_grid $rc_sum $rc_code $rc_eng $rc_ab $rc_win $rc_windows $rc_live $rc_bp $rc_sbd $rc_show; do
  [ "$rc" -ne 0 ] && say "офлайн-приёмка КРАСНАЯ" && exit 1
done
# Живой provenance - НЕ гейт сборки мерок: rc=1 означает найденное состояние (оси победителя
# сняты под компилятором), а не поломку меры. Красным считается только 2 - «проверка не состоялась».
[ "$rc_bplive" -gt 1 ] && say "офлайн-приёмка КРАСНАЯ: provenance не измерен" && exit 1
[ "$rc_bplive" -eq 1 ] && say "ВНИМАНИЕ: provenance осей под вопросом - пересъём подбора в плане"
say "офлайн-приёмка ЗЕЛЁНАЯ"
