#!/usr/bin/env bash
# Перепрогон меры привязки чисел README к первичнику после её правки.
# Три входа: рабочие документы (ждём 0), посаженное несуществующее число (ждём 1),
# битый путь (ждём 2 - «проверка не состоялась»). Код возврата снимаю сразу за мерой.
set -u
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/kit437_readme_number_binding_2026-11-13.py"
ENGINE="C:/Projects/Strata-3060Ti/engine"
LLAMA="C:/Projects/Strata-3060Ti/llama.cpp"
OUT="E:/tmp/out_kit456_number_binding.txt"
BOGUS="E:/tmp/kit456_bogus_claim.md"

echo "=== 0. синтаксис ==="
python -X utf8 -m py_compile "$S"
rc_syntax=$?
echo "rc(py_compile)=$rc_syntax"
if [ "$rc_syntax" -ne 0 ]; then exit 2; fi

echo
echo "=== 1. рабочие документы ==="
python -X utf8 "$S" \
  "$ENGINE/README.md" "$ENGINE/packaging/README.md" \
  "$ENGINE/packaging/kit/README.ru.md" "$ENGINE/packaging/kit/README.en.md" \
  "$LLAMA/bench-3060ti/kit/README.ru.md" "$LLAMA/bench-3060ti/kit/README.en.md" \
  >"$OUT" 2>&1
rc_run=$?
echo "rc(рабочий прогон)=$rc_run  вывод: $OUT"
grep -E "окно прогонов|внутренний разбор|НЕ ПРИВЯЗАНО|ИТОГ|ПРОВЕРКА НЕ СОСТОЯЛАСЬ" "$OUT"
echo "--- последние 24 строки ---"
tail -n 24 "$OUT"

echo
echo "=== 2. контроль: посаженное несуществующее число (ждём rc=1) ==="
printf 'Вес архива 987 654 321 байта, прогон 43444961732, работа job 123456789012.\n' >"$BOGUS"
echo "байт на входе: $(wc -c <"$BOGUS")"
python -X utf8 "$S" "$BOGUS" >"E:/tmp/out_kit456_sabotage.txt" 2>&1
rc_sab=$?
echo "rc(посаженное число)=$rc_sab (ждём 1)"
grep -E "НЕ ПРИВЯЗАНО|ИТОГ" "E:/tmp/out_kit456_sabotage.txt"

echo
echo "=== 3. контроль: битый путь (ждём rc=2 = проверка не состоялась) ==="
python -X utf8 "$S" "E:/tmp/kit456_net_suschestvuet.md" >"E:/tmp/out_kit456_broken.txt" 2>&1
rc_broken=$?
echo "rc(битый вход)=$rc_broken (ждём 2)"
tail -n 3 "E:/tmp/out_kit456_broken.txt"

echo
if [ "$rc_run" -eq 0 ] && [ "$rc_sab" -eq 1 ] && [ "$rc_broken" -eq 2 ]; then
  echo "ВЕРДИКТ: мера работает и различает три случая"
else
  echo "ВЕРДИКТ: мера не проходит контроль (rc_run=$rc_run rc_sab=$rc_sab rc_broken=$rc_broken)"
fi
