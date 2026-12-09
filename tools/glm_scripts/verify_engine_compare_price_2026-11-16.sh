#!/usr/bin/env bash
# Приёмка доделки «вердикт -> ключ победителя + цена переключения» (16.11, офлайн, без GPU).
#
# Зачем: решение «сетку снимай на том же движке или сделай контрольный замер старый/новый»
# принимается по числу, а не по фразе. Пока verdict() возвращал только русскую строку, цена
# смены сборки (пересъём всех клеток рамки) оставалась непроизнесённой, а при распаковке трёх
# значений прежние вызовы падали бы по арности уже в боевом прогоне на GPU.
#
# Мерка требует, чтобы КАЖДЫЙ новый контроль был назван в выводе и равен True, и содержит
# саботаж: заведомо отсутствующее имя обязано НЕ находиться.
set -u
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
LEAK="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
[ -x "$PY" ] || PY=python

OUT="$S/../2026-11-16_session/verify-engine-compare-price.log"
: > "$OUT"
say() { printf '%s\n' "$*" | tee -a "$OUT"; }

say "=== 1. компиляция ==="
"$PY" -m py_compile "$S/engine_compare_2026-11-16.py" 2>&1 | tee -a "$OUT"
rc_comp=${PIPESTATUS[0]}
[ "$rc_comp" -eq 0 ] && say "  py_compile ok" || say "  py_compile КРАСНО"

say ""
say "=== 2. selftest мерки: новые контроли по именам ==="
"$PY" -X utf8 "$S/engine_compare_2026-11-16.py" --selftest > /tmp/ec.txt 2>&1
rc_self=$?
grep -oE "selftest: [A-Za-z]+" /tmp/ec.txt | tee -a "$OUT"
EC_CTRL="verdict_prefers_faster verdict_tie_has_no_winner verdict_no_pair_has_no_winner covered_cells_rule covered_cells_without_tags price_split_by_leg price_of_empty_grid preflight_idle_stand_runs preflight_gate_blocks_engine preflight_force_allows_engine preflight_force_never_allows_compiler current_build_no_price no_winner_no_price"
rc_ctrl=0
for k in $EC_CTRL; do
  if grep -q "${k}=True" /tmp/ec.txt; then say "  ${k}=True"; else say "  НАХОДКА: ${k} отсутствует или не True"; rc_ctrl=1; fi
done
say "  полный вывод selftest:"
sed 's/^/    /' /tmp/ec.txt | tee -a "$OUT"

say ""
say "=== 3. арность вызовов: verdict возвращает три значения, все распакованы ==="
n_ret=$(grep -cE "^def verdict" "$S/engine_compare_2026-11-16.py")
n_unpack=$(grep -cE "= verdict\(" "$S/engine_compare_2026-11-16.py")
n_two=$(grep -cE "^\s*who, line = verdict\(" "$S/engine_compare_2026-11-16.py")
say "  определений verdict=${n_ret}, вызовов=${n_unpack}, вызовов с двумя именами=${n_two} (надо 0)"
rc_arity=0
[ "$n_two" -ne 0 ] && { say "  НАХОДКА: остался вызов, распаковывающий два значения"; rc_arity=1; }
grep -qE "GRID_TAGS_OK" "$S/engine_compare_2026-11-16.py" \
  && { say "  НАХОДКА: модульный мутабельный GRID_TAGS_OK не удалён"; rc_arity=1; } \
  || say "  глобальная копия правила не найдена - клетки считаются по GRID_TAGS носителя"

say ""
say "=== 3b. мёртвая ветка --force: флаг обязан доходить до решения префлайта ==="
# Прежний путь был такой: main при --force вызывал run_measure_no_gate, тот отказывал только под
# компилятором, а затем run_measure отказывал при ЛЮБОЙ занятости. То есть флаг не разрешал
# ничего, и замер вне очереди был невозможен даже на свободной памяти с чужым движком.
if grep -qE "run_measure_no_gate" "$S/engine_compare_2026-11-16.py"; then
  say "  НАХОДКА: мёртвая обёртка run_measure_no_gate осталась в файле"; rc_arity=1
else
  say "  обёртка удалена - один путь через run_measure(gate=...)"
fi
grep -qE "gate=not a\.force" "$S/engine_compare_2026-11-16.py" \
  && say "  --force доходит до префлайта: gate=not a.force" \
  || { say "  НАХОДКА: --force никуда не передаётся, флаг снова мёртвый"; rc_arity=1; }

say ""
say "=== 4. саботаж меры: grep по выводу обязан краснеть на отсутствующем контроле ==="
rc_sab=0
if grep -q "covered_cells_that_never_exist=True" /tmp/ec.txt; then
  say "  САБОТАЖ НЕ СРАБОТАЛ: grep нашёл то, чего в выводе нет"; rc_sab=1
else
  say "  контроль-призрак не найден (как и должно быть)"
fi

say ""
say "=== 5. живой свод цены переключения (только чтение артефакта, GPU не трогается) ==="
# Отдельный мини-прогон: switch_cost обязан назвать число клеток из реального артефакта,
# иначе «цена» осталась бы текстом, который никогда не печатался.
"$PY" -X utf8 -c "import importlib.util,sys,pathlib
p=pathlib.Path(r'$S/engine_compare_2026-11-16.py')
spec=importlib.util.spec_from_file_location('ec',p); m=importlib.util.module_from_spec(spec); sys.modules['ec']=m; spec.loader.exec_module(m)
g=m.carrier(); print(m.switch_cost(g))" 2>&1 | tee -a "$OUT"
rc_cost=${PIPESTATUS[0]}

say ""
say "=== 6. состояние стенда и соседки (префлайт, ничего не запускаем) ==="
"$PY" -X utf8 -c "import importlib.util,sys,pathlib
p=pathlib.Path(r'$S/engine_compare_2026-11-16.py')
spec=importlib.util.spec_from_file_location('ec',p); m=importlib.util.module_from_spec(spec); sys.modules['ec']=m; spec.loader.exec_module(m)
b,l=m.stand_busy(); print('стенд занят' if b else 'стенд свободен', '| строк', len(l)); print('\\n'.join(l));
print('компиляция жива:', m.build_is_toolchain_busy(l))" 2>&1 | tee -a "$OUT"

say ""
say "=== 7. leakcheck по правленым файлам (0 чисто, 1 находки, 2 проверка не состоялась) ==="
rc_leak=0
for f in "$S/engine_compare_2026-11-16.py" "$S/verify_engine_compare_price_2026-11-16.sh"; do
  python -X utf8 "$LEAK" --prose "$f" 2>&1 | tee -a "$OUT"
  rc=${PIPESTATUS[0]}
  [ "$rc" -ne 0 ] && { say "  leakcheck rc=$rc файл: $(basename $f)"; rc_leak=1; } \
    || say "  чисто: $(basename $f)"
done

say ""
say "ВЕРДИКТ: rc_compile=$rc_comp rc_selftest=$rc_self rc_controls=$rc_ctrl rc_arity=$rc_arity rc_sabotage=$rc_sab rc_cost=$rc_cost rc_leak=$rc_leak"
for rc in $rc_comp $rc_self $rc_ctrl $rc_arity $rc_sab $rc_cost $rc_leak; do
  [ "$rc" -ne 0 ] && say "приёмка КРАСНАЯ" && exit 1
done
say "приёмка ЗЕЛЁНАЯ: вердикт отдаёт ключ победителя, цена переключения считается по правилу носителя и печатается только при смене сборки"
