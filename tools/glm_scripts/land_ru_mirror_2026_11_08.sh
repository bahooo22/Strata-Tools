#!/usr/bin/env bash
# Ставит русское зеркало отчёта stock-vs-fork на место и проверяет, что зеркало полно.
set -uo pipefail

SRC="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session/stock-vs-fork-ru-mirror.md"
DST="C:/Projects/Strata-3060Ti/docs/reports/2026-11-08-stock-vs-fork.ru.md"
EN="C:/Projects/Strata-3060Ti/docs/reports/2026-11-08-stock-vs-fork.md"
BAK="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session/backup-stock-vs-fork.ru-before-mirror.md"
LEAK="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"

echo "== исходные размеры до переноса =="
wc -l -c "$SRC" "$DST" "$EN"

cp "$DST" "$BAK" && echo "backup: $BAK"

cp "$SRC" "$DST" && echo "landed: $DST"

echo "== после переноса: идентичны ли зеркало и источник =="
if cmp -s "$SRC" "$DST"; then echo "cmp: identical"; else echo "cmp: DIFFER"; fi

echo "== маркеры-заполнители =="
printf 'EN {{no measurement}}: %s\n' "$(grep -o '{{no measurement}}' "$EN" | wc -l)"
printf 'RU {{нет меры}}:      %s\n' "$(grep -o '{{нет меры}}' "$DST" | wc -l)"
printf 'RU leftover {{команда}}: %s\n' "$(grep -o '{{команда}}' "$DST" | wc -l)"
printf 'RU leftover {{проверить}}: %s\n' "$(grep -o '{{проверить}}' "$DST" | wc -l)"

echo "== заголовки RU против EN (структура обязана совпасть) =="
diff <(grep -E '^#{1,3} ' "$EN" | sed 's/[[:space:]]*$//') \
     <(grep -E '^#{1,3} ' "$DST" | sed 's/[[:space:]]*$//') \
  && echo "headings: same count and text-prefix layout" || echo "headings: см. diff выше (тексты разные по языку, число и порядок -- ориентир)"
printf 'EN headings: %s   RU headings: %s\n' \
  "$(grep -cE '^#{1,3} ' "$EN")" "$(grep -cE '^#{1,3} ' "$DST")"

echo "== строки таблиц: число и число колонок должны совпадать =="
printf 'EN table rows: %s   RU table rows: %s\n' \
  "$(grep -c '^|' "$EN")" "$(grep -c '^|' "$DST")"

echo "== якоря файлов: каждый путь из RU обязан упоминаться в EN или существовать =="
grep -oE '[A-Za-z0-9_./-]+\.(md|py|json|jsonl|txt|bat|cu|cpp|hpp|ps1|h)' "$DST" | sort -u > /tmp/ru_refs.txt
grep -oE '[A-Za-z0-9_./-]+\.(md|py|json|jsonl|txt|bat|cu|cpp|hpp|ps1|h)' "$EN" | sort -u > /tmp/en_refs.txt
echo "-- только в RU (проверить вручную):"
comm -23 /tmp/ru_refs.txt /tmp/en_refs.txt

echo "== leakcheck =="
if [ -f "$LEAK" ]; then
  python "$LEAK" --prose "$DST"; echo "leakcheck rc=$?"
else
  echo "leakcheck не найден по $LEAK"
fi
