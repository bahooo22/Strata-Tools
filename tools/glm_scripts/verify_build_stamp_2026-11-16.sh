#!/usr/bin/env bash
# Приёмка правки «сборка в каждой записи» (16.11, офлайн, без GPU).
#
# Зачем: пользователь оставил развилку «сетку снимай на том же движке или сделай контрольный
# замер старый/новый, если новый лучше - на новом». Если перепиннинг случится посреди вечера,
# в одном grid16-2026-11-16.jsonl лягут точки двух сборок, а медиана клетки усреднит их молча
# и даст число, которого нет ни в одном замере. Правка: носитель берёт сборки из окружения,
# штампует их имя в каждой записи и считает медиану по точкам последней сборки; сводка
# переиспользует то же правило у носителя (своя копия показала бы в своде одно, в лесенке - другое).
#
# Мерка не доверяет общему «selftest: ok»: она требует, чтобы КАЖДЫЙ новый контроль был назван
# в выводе и равен True, и содержит саботажи - заведомо отсутствующее имя обязано НЕ находиться.
# Иначе grep по выводу был бы зелёным на пустом утверждении.
set -u
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
LEAK="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
[ -x "$PY" ] || PY=python

OUT="$S/../2026-11-16_session/verify-build-stamp.log"
: > "$OUT"
say() { printf '%s\n' "$*" | tee -a "$OUT"; }

say "=== 1. компиляция правленых файлов ==="
rc_comp=0
for f in "$S/grid16_run_2026-11-16.py" "$S/grid16_summary_2026-11-16.py" "$S/set_build_dir_2026-11-16.py"; do
  "$PY" -m py_compile "$f" 2>&1 | tee -a "$OUT"
  [ "${PIPESTATUS[0]}" -ne 0 ] && { say "  py_compile КРАСНО: $f"; rc_comp=1; } \
    || say "  py_compile ok: $f"
done

say ""
say "=== 2. selftest носителя: новые контроли по именам ==="
"$PY" -X utf8 "$S/grid16_run_2026-11-16.py" --selftest > /tmp/bs-grid.txt 2>&1
rc_grid=$?
# Вердикт selftest печатается строчными («selftest: ok»), поэтому класс букв - [A-Za-z]:
# паттерн только с заглавными печатал пустую строку, и «ok» нельзя было отличить от «FAIL».
grep -oE "selftest: [A-Za-z]+" /tmp/bs-grid.txt | tee -a "$OUT"
GRID_CTRL="env_overrides_build env_blank_keeps_default file_sets_build_dir file_key_case_and_comment env_beats_file no_file_no_env_is_default stamp_follows_exe_not_variable mixed_builds_not_averaged legacy_rows_untouched basis_needs_same_build emit_stamps_current_build emit_keeps_explicit_build"
rc_ctrl=0
for k in $GRID_CTRL; do
  if grep -q "${k}=True" /tmp/bs-grid.txt; then say "  ${k}=True"; else say "  НАХОДКА: ${k} отсутствует или не True"; rc_ctrl=1; fi
done

say ""
say "=== 3. selftest переключателя сборок (файл, а не правка носителя) ==="
"$PY" -X utf8 "$S/set_build_dir_2026-11-16.py" --selftest > /tmp/bs-sbd.txt 2>&1
rc_sbd=$?
grep -oE "set_build_dir: [A-Za-z]+" /tmp/bs-sbd.txt | tee -a "$OUT"
SBD_CTRL="creates_both_keys replaces_in_place keeps_comments blank_and_bare_ignored missing_exe_refused"
for k in $SBD_CTRL; do
  if grep -q "${k}=True" /tmp/bs-sbd.txt; then say "  ${k}=True"; else say "  НАХОДКА: ${k} отсутствует или не True"; rc_ctrl=1; fi
done

say ""
say "=== 4. живой --show: что носитель видит прямо сейчас (только чтение) ==="
"$PY" -X utf8 "$S/set_build_dir_2026-11-16.py" --show 2>&1 | tee -a "$OUT"
rc_show=${PIPESTATUS[0]}

say ""
say "=== 5. selftest сводки: медиана клетки по последней сборке ==="
"$PY" -X utf8 "$S/grid16_summary_2026-11-16.py" --selftest > /tmp/bs-sum.txt 2>&1
rc_sum=$?
grep -oE "сводчик: [A-Za-z]+" /tmp/bs-sum.txt | tee -a "$OUT"
SUM_CTRL="newest_build_wins_in_cell newest_build_by_order_not_value rows_without_build_are_one_build"
for k in $SUM_CTRL; do
  if grep -q "${k}=True" /tmp/bs-sum.txt; then say "  ${k}=True"; else say "  НАХОДКА: ${k} отсутствует или не True"; rc_ctrl=1; fi
done

say ""
say "=== 6. саботаж меры: grep по выводу обязан краснеть на отсутствующем контроле ==="
if grep -q "emit_stamps_current_build=False" /tmp/bs-grid.txt; then
  say "  САБОТАЖ НЕ СРАБОТАЛ: grep нашёл то, чего в выводе нет"; rc_ctrl=1
else
  say "  контроль-призрак не найден (как и должно быть) - grep по именам работает"
fi

say ""
say "=== 7. живой свод: строка о сборке (84 записи без поля build = одна сборка) ==="
"$PY" -X utf8 "$S/grid16_summary_2026-11-16.py" 2>&1 | grep -E "^(СБОРКА|ГРЯЗЬ)" | tee -a "$OUT"
rc_live=${PIPESTATUS[0]}

say ""
say "=== 8. leakcheck по правленым файлам (0 чисто, 1 находки, 2 проверка не состоялась) ==="
rc_leak=0
for f in "$S/grid16_run_2026-11-16.py" "$S/grid16_summary_2026-11-16.py" "$S/set_build_dir_2026-11-16.py" \
         "$S/verify_build_stamp_2026-11-16.sh"; do
  python -X utf8 "$LEAK" --prose "$f"
  rc=$?
  [ "$rc" -ne 0 ] && { say "  leakcheck rc=$rc: $f"; rc_leak=1; } || say "  чисто: $f"
done

say ""
say "ВЕРДИКТ: rc_compile=$rc_comp rc_grid=$rc_grid rc_set_build=$rc_sbd rc_show=$rc_show rc_summary=$rc_sum rc_controls=$rc_ctrl rc_live=$rc_live rc_leak=$rc_leak"
for rc in $rc_comp $rc_grid $rc_sbd $rc_show $rc_sum $rc_ctrl $rc_live $rc_leak; do
  [ "$rc" -ne 0 ] && say "приёмка КРАСНАЯ" && exit 1
done
say "приёмка ЗЕЛЁНАЯ: сборки задаются окружением, штамуются в записях и не смешиваются в медиане"
