#!/usr/bin/env bash
# Публикация двух сравнительных SVG из литералов + сверка во всех трёх местах и самопроверка.
# Нужна после каждой правки подписей/чисел в make_compare_charts.py: мера «дефолт воспроизводит
# опубликованный файл побайтово» обязана вернуться к зелёному, иначе витрина показывает старое.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
S="$(cd "$(dirname "$0")" && pwd)"
G="$S/../.."   # _work_with_llm
P='C:/Projects/Strata-3060Ti'

echo '=== 1. генерация в docs/assets (режим литералов, без --data) ==='
python "$S/make_compare_charts.py" --out "$P/docs/assets"
rc_gen=$?

echo
echo '=== 2. перенос копий в оба форка ==='
for d in "$P/engine/docs/assets" "$P/llama.cpp/bench-3060ti/assets"; do
  mkdir -p "$d"
  cp -f "$P/docs/assets/quant-compare.svg" "$P/docs/assets/models-windows.svg" "$d/" && echo "скопировано в $d"
done

echo
echo '=== 3. --check по всем трём каталогам (ничего не пишет) ==='
for d in "$P/docs/assets" "$P/engine/docs/assets" "$P/llama.cpp/bench-3060ti/assets"; do
  python "$S/make_compare_charts.py" --out "$d" --check
  echo "rc(check $d)=$?"
done

echo
echo '=== 4. контрольные суммы опубликованного ==='
sha1sum "$P/docs/assets/quant-compare.svg" "$P/docs/assets/models-windows.svg" \
        "$P/engine/docs/assets/quant-compare.svg" "$P/engine/docs/assets/models-windows.svg" \
        "$P/llama.cpp/bench-3060ti/assets/quant-compare.svg" "$P/llama.cpp/bench-3060ti/assets/models-windows.svg"

echo
echo '=== 5. самопроверка генератора (побайтовая мера дефолта) ==='
python "$S/make_compare_charts.py" --selftest
rc_st=$?

echo
echo '=== 6. витрина: автоскан не должен увидеть ничего нового ==='
python "$P/docs/build_manifest.py" --check
rc_man=$?

echo
echo "ИТОГ: gen=$rc_gen selftest=$rc_st manifest=$rc_man"
exit $((rc_gen + rc_st + rc_man))
