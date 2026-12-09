#!/usr/bin/env bash
# Публикация двух progress-графиков из выжимки stageK-chart-data.json и сверка во всех местах.
# Нужна после правки генератора или якорей в src: витрина и копия в форке обязаны совпадать
# побайтово, иначе форк показывает старые подписи (замер 10.11: две строки разошлись).
# В llama.cpp/bench-3060ti/assets этих двух графиков нет намеренно: они про Страту и общий VRAM.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
S="$(cd "$(dirname "$0")" && pwd)"
P='C:/Projects/Strata-3060Ti'
SESS='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session'

echo '=== 1. генерация в docs/assets (числа из --src, не из литералов) ==='
python "$S/make_progress_charts.py" --out "$P/docs/assets"
rc_gen=$?

echo
echo '=== 2. перенос копий в форк Strata ==='
mkdir -p "$P/engine/docs/assets"
cp -f "$P/docs/assets/progress-96k.svg" "$P/docs/assets/windows-vram.svg" "$P/engine/docs/assets/" \
  && echo "скопировано в engine/docs/assets"
rc_cp=$?

echo
echo '=== 3. --check по витрине и копии (ничего не пишет) ==='
for d in "$P/docs/assets" "$P/engine/docs/assets"; do
  python "$S/make_progress_charts.py" --out "$d" --check
  echo "rc(check $d)=$?"
done

echo
echo '=== 4. контрольные суммы опубликованного ==='
sha1sum "$P/docs/assets/progress-96k.svg" "$P/docs/assets/windows-vram.svg" \
        "$P/engine/docs/assets/progress-96k.svg" "$P/engine/docs/assets/windows-vram.svg"

echo
echo '=== 5. самопроверка генератора (провенанс 26 чисел + три саботажа) ==='
python "$S/make_progress_charts.py" --selftest
rc_st=$?

echo
echo '=== 6. мера синхронности всех SVG-копий ==='
python "$S/chart_sync_check_2026-11-11.py" --json "$SESS/chart-sync-after.json"
rc_sync=$?

echo
echo '=== 7. витрина: автоскан не должен увидеть ничего нового ==='
python "$P/docs/build_manifest.py" --check
rc_man=$?

echo
echo "ИТОГ: gen=$rc_gen cp=$rc_cp selftest=$rc_st sync=$rc_sync manifest=$rc_man"
exit $((rc_gen + rc_cp + rc_st + rc_sync + rc_man))