#!/usr/bin/env bash
# Что реально в Q5-логах: длина прогона, финальный prompt eval и вывод штатной мерки затухания.
# Нужно проверить строки «llmfan Q5_K_S 80k/128k = 703.8/663.0 pp» из таблицы раздела 5.
set -u
TMP=/e/tmp
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
DECAY="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/llama_pp_decay.py"

for f in llama-bench-llmfan-q5-128k.log llama-bench-kat-q5-128k.log \
         llama-q5-coder-96k.log llama-q5-smart-96k.log \
         q5ks-96k-master.log q5ks-96k-old.log; do
  p="$TMP/$f"
  echo "=== $f"
  [ -f "$p" ] || { echo "  нет файла"; continue; }
  echo "  строк print_timing: $(grep -a -c 'prompt processing' "$p")"
  echo "  первая/последняя print_timing:"
  grep -a 'prompt processing' "$p" | sed -n '1p;$p' | sed 's/^/    /'
  echo "  финальный prompt eval:"
  grep -a 'prompt eval time' "$p" | tail -n 2 | sed 's/^/    /'
done

echo
echo "== штатная мерка затухания по всем шести =="
"$PY" -X utf8 "$DECAY" \
  "$TMP/llama-bench-llmfan-q5-128k.log" \
  "$TMP/llama-bench-kat-q5-128k.log" \
  "$TMP/llama-q5-coder-96k.log" \
  "$TMP/llama-q5-smart-96k.log" \
  "$TMP/q5ks-96k-master.log" \
  "$TMP/q5ks-96k-old.log"
echo "decay rc=$?"
