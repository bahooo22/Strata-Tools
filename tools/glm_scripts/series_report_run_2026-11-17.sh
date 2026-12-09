#!/usr/bin/env bash
# Маршрут JSONL, пункт 4: дельты pp/tg меркой docs/scripts/research/series_report.py.
# Носители формата bench_dialog взяты списком из probe_series_inputs_2026-11-17.py
# (просканировано 8280 файлов, найдено 32; series-fixture.log — синтетика самопроверки,
# дубликаты m96-*/m128-*/q4km-96k-master из E:\tmp опущены).
# Серии группируются по своей базе: дельта между ногами разных движков процентом правки не считается.
set -u
cd /c/Projects/Strata-3060Ti || exit 2
GLM4=/e/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-04_session
GLM2=/e/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-02_session
SR="docs/scripts/research/series_report.py"
OUT=/e/tmp/series-report-2026-11-17.md
JSON=/e/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-17_session/series-report-2026-11-17.json
: > "$OUT"

run() {
  local label="$1" base="$2"; shift 2
  {
    echo "## $label"
    echo
  } >> "$OUT"
  python -X utf8 $SR "$@" --baseline "$base" >> "$OUT" 2>&1
  echo "rc=$? (база: $base)" >> "$OUT"
  echo >> "$OUT"
  python -X utf8 $SR "$@" --baseline "$base" --json >> "$JSON" 2>&1
  echo >> "$JSON"
}

echo "# Дельты серий bench_dialog, снято 17.11 меркой series_report.py" > "$OUT"
echo >> "$OUT"
: > "$JSON"

run "Серия рычагов Страты на 96k (база m96-base-1)" m96-base-1 \
  "$GLM4/m96-base-1.log" "$GLM4/m96-base-2.log" "$GLM4/m96-up-1.log" "$GLM4/m96-up-2.log" \
  "$GLM4/m96-chunk0.log"

run "Серия рычагов Страты на 128k (база m128-base-1)" m128-base-1 \
  "$GLM4/m128-base-1.log" "$GLM4/m128-up-1.log" "$GLM4/m128-prof.log"

run "Модельные ноги 96k: Q4_K_M до и после whitelist (база q4km-96k-old)" q4km-96k-old \
  /e/tmp/q4km-96k-old.log "$GLM4/q4km-96k-master.log" /e/tmp/q5ks-96k-master.log \
  "$GLM4/m96-base-1.log"

run "llama-нога 96k: фиксы против SSD-базы (база dialog-96k-ssd)" dialog-96k-ssd \
  /e/tmp/baseline_llama_96k.log /e/tmp/fixes-96k.log /e/tmp/fix29941-96k.log

run "llama-нога 128k: ncmoe / ub / pinned (база llama128-mmap-r2)" llama128-mmap-r2 \
  "$GLM2/llama128-mmap-r2.txt" "$GLM2/ab_128k_llama_results.txt" \
  "$GLM2/ab_128k_llama_ub4096_r2.txt" "$GLM2/llama128-pinned.txt" \
  "$GLM2/llama128-pinned-offload.txt" /e/tmp/baseline_llama_128k.log

echo "## 80k: единственная нога без базы (диалог KAT)" >> "$OUT"
python -X utf8 $SR "$GLM2/dialog-80k-kat.jsonl" >> "$OUT" 2>&1
echo "rc=$? (без --baseline: дельта не определена, это одна нога)" >> "$OUT"

echo "отчёт: $OUT"
echo "машинный вывод: $JSON"
