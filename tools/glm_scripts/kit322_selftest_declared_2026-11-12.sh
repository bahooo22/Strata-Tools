#!/bin/bash
# ci-gates зовёт -SelfTest у трёх скриптов и --selftest у двух других. Мера по первому носителю
# этого не видит: флаг, объявленный только в install_cuda_redist.ps1, засчитался бы и для build_kit.
# Здесь - построчная сверка вызова с объявлениями конкретного файла.
# Вызов: kit322_selftest_declared_2026-11-12.sh
# Коды: 0 - все пары вызов/носитель подтверждены, 1 - находка, 2 - вход не прочитан.
set -u
CI=/c/Projects/Strata-3060Ti/engine/packaging/kit/ci
fail=0
for s in build_kit.ps1 pack_kit.ps1 install_cuda_redist.ps1; do
    [ -s "$CI/$s" ] || { echo "ОТКАЗ: нет или пуст $CI/$s"; exit 2; }
    n=$(head -80 "$CI/$s" | tr -d '\r' | grep -cE '\][[:space:]]*\$SelfTest\b')
    if [ "$n" -gt 0 ]; then echo "ok: $s объявляет -SelfTest ($n)"
    else echo "НАХОДКА: $s не объявляет -SelfTest, а ci-gates его зовёт"; fail=1; fi
done
for s in patch_markers.py verify_zip.sh; do
    [ -s "$CI/$s" ] || { echo "ОТКАЗ: нет или пуст $CI/$s"; exit 2; }
    n=$(tr -d '\r' < "$CI/$s" | grep -cE -e '--selftest')
    if [ "$n" -gt 0 ]; then echo "ok: $s понимает --selftest ($n упоминаний)"
    else echo "НАХОДКА: $s не поддерживает --selftest"; fail=1; fi
done
[ $fail -eq 0 ] || { echo "ИТОГ: вызовы -SelfTest не обеспечены"; exit 1; }
echo "ИТОГ: SELFTEST-ВЫЗОВЫ ПОДТВЕРЖДЕНЫ (5/5)"
