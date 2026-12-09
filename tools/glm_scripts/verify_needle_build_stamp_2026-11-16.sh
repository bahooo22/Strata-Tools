#!/usr/bin/env bash
# Приёмка штампа сборки в иглах (16.11, офлайн, без GPU).
#
# Зачем: 16.11 решение о движке принимается контрольным замером старый/новый, и после смены
# сборки пересъёма требуют не только pp/tg, но и иглы. Очереди 2-11 вызывают needle_run с
# готовым профилем из E:\tmp\grid16, а профиль несёт exe прежней сборки - то есть игла меряла
# бы старый движок и ложила результат в ту же таблицу, что и новая сетка, без единого слова.
#
# Мерка требует, чтобы КАЖДЫЙ новый контроль был назван в выводе и равен True, и содержит
# саботаж: заведомо отсутствующее имя обязано НЕ находиться.
set -u
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
LEAK="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
[ -x "$PY" ] || PY=python

OUT="$S/../2026-11-16_session/verify-needle-build-stamp.log"
: > "$OUT"
say() { printf '%s\n' "$*" | tee -a "$OUT"; }

say "=== 1. компиляция иглы ==="
"$PY" -m py_compile "$S/needle_run.py" 2>&1 | tee -a "$OUT"
rc_comp=${PIPESTATUS[0]}
[ "$rc_comp" -eq 0 ] && say "  py_compile ok" || say "  py_compile КРАСНО"

say ""
say "=== 2. selftest иглы: новые контроли по именам ==="
"$PY" -X utf8 "$S/needle_run.py" --selftest > /tmp/nb.txt 2>&1
rc_self=$?
grep -oE "selftest: [A-Za-z]+" /tmp/nb.txt | tee -a "$OUT"
NB_CTRL="switcher_rule_home_exists stamp_is_parent_dir_name config_without_exe_has_no_stamp same_path_case_insensitive different_path_warns stamp_survives_mismatch carrier_resolves_live_exe"
rc_ctrl=0
for k in $NB_CTRL; do
  if grep -q "${k}=True" /tmp/nb.txt; then say "  ${k}=True"; else say "  НАХОДКА: ${k} отсутствует или не True"; rc_ctrl=1; fi
done
say "  полный вывод selftest:"
sed 's/^/    /' /tmp/nb.txt | tee -a "$OUT"

say ""
say "=== 3. саботаж: grep по выводу обязан краснеть на отсутствующем контроле ==="
rc_sab=0
if grep -q "control_that_was_never_written=True" /tmp/nb.txt; then
  say "  САБОТАЖ НЕ СРАБОТАЛ: grep нашёл то, чего в выводе нет"; rc_sab=1
else
  say "  контроль-призрак не найден (как и должно быть)"
fi

say ""
say "=== 4. живой --dry-run по профилю сетки: печать build без движка и без VRAM ==="
PROF="E:/tmp/grid16/grid16-heretic-q4km-96k.json"
rc_dry=1
if [ -f "$PROF" ]; then
  "$PY" -X utf8 "$S/needle_run.py" --cfg "$PROF" --tokens 4096 --port 8199 --dry-run 2>&1 | tee -a "$OUT"
  rc_dry=${PIPESTATUS[0]}
else
  say "  профиль $PROF отсутствует - живая проверка штампа не состоялась"
fi

say ""
say "=== 5. префлайт вызывающих очередей: кто вообще поднимает иглу ==="
grep -rl "needle_run.py" "$S" 2>/dev/null | sed 's|.*/||' | sort | tee -a /tmp/nb-callers.txt | tee -a "$OUT"
say "  вызывающих файлов: $(wc -l < /tmp/nb-callers.txt)"
# Профили в E:\tmp\grid16 пересобираются носителем, поэтому предупреждение об устаревшем пути
# обязан показать хотя бы один живой прогон dry-run выше; здесь только перечисляем вызывающих,
# ничего не правим.

say ""
say "=== 6. leakcheck по правленым файлам (0 чисто, 1 находки, 2 проверка не состоялась) ==="
rc_leak=0
for f in "$S/needle_run.py" "$S/verify_needle_build_stamp_2026-11-16.sh"; do
  python -X utf8 "$LEAK" --prose "$f" 2>&1 | tee -a "$OUT"
  rc=${PIPESTATUS[0]}
  [ "$rc" -ne 0 ] && { say "  leakcheck rc=$rc файл: $(basename $f)"; rc_leak=1; } \
    || say "  чисто: $(basename $f)"
done

say ""
say "ВЕРДИКТ: rc_compile=$rc_comp rc_selftest=$rc_self rc_controls=$rc_ctrl rc_sabotage=$rc_sab rc_dry=$rc_dry rc_leak=$rc_leak"
for rc in $rc_comp $rc_self $rc_ctrl $rc_sab $rc_dry $rc_leak; do
  [ "$rc" -ne 0 ] && say "приёмка КРАСНАЯ" && exit 1
done
say "приёмка ЗЕЛЁНАЯ: игла штамдует сборку профиля и предупреждает, если профиль старше выбранной сборки"
