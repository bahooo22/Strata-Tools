#!/usr/bin/env bash
# Сверка черновика publish-draft-strata-comment.md с первичниками (этап 6 плана).
# Печатает дословные строки первичника по якорям таблицы сверки черновика.
set -u
DOCS=/c/Projects/Strata-3060Ti/docs
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1

sec() { echo; echo "===== $1 ====="; }

sec "grid-2026-11-07.md : 1-50 (сетка KAT + сырые строки движка + FA-замечание + llama rows)"
sed -n '1,50p' "$DOCS/measurements/grid-2026-11-07.md" | cat -n

sec "grid-2026-11-08.md : 30-50 (секция 1, heretic Q4_K_M)"
sed -n '30,50p' "$DOCS/measurements/grid-2026-11-08.md" | cat -n

sec "grid-2026-11-08.md : 100-170 (секции 3.1-3.4, сток)"
sed -n '100,170p' "$DOCS/measurements/grid-2026-11-08.md" | cat -n

sec "grid-2026-11-08.md : 188-215 (секция 4.1, HauhauCS)"
sed -n '188,215p' "$DOCS/measurements/grid-2026-11-08.md" | cat -n

sec "kv-types-q36-2026-11-01.md : якоря 48k / 20.5 / 35.3 / 151.6 / 163.1 / 18 / 45"
grep -n -e '48k' -e '20\.5' -e '35\.3' -e '151\.6' -e '163\.1' -e 'q4_0' "$DOCS/measurements/kv-types-q36-2026-11-01.md" | head -60

sec "reports/2026-11-08-stock-vs-fork.md : якоря att_rows / 7040 / 990 / 792 / 5.5 / 37 / 562 / 326 / 23 / 17"
grep -n -e 'att_rows' -e '7040' -e '990' -e '792' -e '5\.5' -e '37' -e '562' -e '326' -e ' 23' -e ' 17' "$DOCS/reports/2026-11-08-stock-vs-fork.md" | head -60

sec "ssm_alpha / IQ4_XS отказ загрузчика стока (по всем docs)"
grep -rn 'ssm_alpha' "$DOCS" | head -20

sec "plan/2026-11-05-optimization-plan.md : 295-320 (изолированная A/B super-chunk)"
sed -n '295,320p' "$DOCS/plan/2026-11-05-optimization-plan.md" | cat -n

sec "research/llama-h2d-overlap.ru.md : якоря 987.3 / 985.9 / 979.3 / 986.7 / a672c953 / SHA"
grep -n -e '987\.3' -e '985\.9' -e '979\.3' -e '986\.7' -e 'a672c953' -e '6c01da62' "$DOCS/research/llama-h2d-overlap.ru.md" | head -30

sec "split-K : любые изолированные меры pp/tg по docs"
grep -rn -e 'split-K' -e 'split K' "$DOCS" | grep -v '\.en\.md' | head -25

sec "MTP 2 / att-mb 64 на 64k и 80k (профили harness/config)"
grep -rln -e '"mtp"' /c/Projects/Strata-3060Ti/harness/config 2>/dev/null | head -20
for f in /c/Projects/Strata-3060Ti/harness/config/strata-kat-iq4xs-*.json; do
  echo "--- $(basename "$f")"
  grep -n -e 'mtp' -e 'att_mb' -e 'vram_reserve' -e 'prefill' -e 'ctx' "$f" | head -12
done

sec "176k/192k : 139 276 токенов заполнения и 927.0 / 12.4 / 929.4 / 13.0"
grep -rn -e '176k' -e '192k' "$DOCS/measurements/grid-2026-11-08.md" | head -20

sec "итог: объёры первичников"
for f in "$DOCS/measurements/grid-2026-11-07.md" "$DOCS/measurements/grid-2026-11-08.md" \
         "$DOCS/measurements/kv-types-q36-2026-11-01.md" "$DOCS/reports/2026-11-08-stock-vs-fork.md" \
         "$DOCS/plan/2026-11-05-optimization-plan.md" "$DOCS/research/llama-h2d-overlap.ru.md"; do
  printf '%s lines=%s bytes=%s\n' "$(basename "$f")" "$(wc -l < "$f")" "$(wc -c < "$f")"
done
