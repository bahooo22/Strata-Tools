#!/bin/bash
# Ищем журнал движка, подтверждающий строки 07.11: 700.4 на 80k и 660.5 на 128k для Q5_K_S.
echo "== файлы, где встречаются 700.4 / 660.5 (логи, txt, jsonl, md) =="
grep -rl -e '700\.4' -e '660\.5' "E:/tmp" "C:/Projects/Strata-3060Ti/harness/logs" 2>/dev/null | head -20

echo
echo "== строки print_timing с pp 700.4 / 660.5 в этих файлах =="
for f in $(grep -rl -e '700\.4' -e '660\.5' "E:/tmp" "C:/Projects/Strata-3060Ti/harness/logs" 2>/dev/null | head -10); do
  echo "--- $f"
  grep -n -e 'eval time = .* 700\.4' -e 'eval time = .* 660\.5' -e '700\.4 tokens per second' -e '660\.5 tokens per second' "$f" | head -6
done

echo
echo "== контекст строк 68-69 в сетке 07.11 (RU) =="
sed -n '60,75p' "C:/Projects/Strata-3060Ti/docs/measurements/grid-2026-11-07.md"

echo
echo "== как 07.11 описывает источник этих чисел =="
grep -n -B3 -A3 "SHA 0f7dab35\|caabd2" "C:/Projects/Strata-3060Ti/docs/measurements/grid-2026-11-07.en.md" | head -30
