#!/usr/bin/env bash
# Этап J: штатная мерка затухания prefill (glm/scripts/llama_pp_decay.py) по пяти журналам
# heretic Q4_K_M 08.11 плюс снимок строки print_timing и счётчика строк чанка из тех же журналов.
# Только чтение файлов; ничего не запускается на GPU.
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
GLM="E:/eXample/Documents/Source/Github/_work_with_llm/glm"
DECAY="$GLM/scripts/llama_pp_decay.py"
OUT="$GLM/2026-11-08_session/stage-J-log-probe.txt"

: > "$OUT"
for w in 64k 80k 96k 128k 160k; do
  f="E:/tmp/llama-heretic-q4km-$w-p1.log"
  {
    echo "=== окно $w"
    echo "файл: $f"
    if [ ! -e "$f" ]; then
      echo "НЕТ ФАЙЛА"
      echo
      continue
    fi
    echo "байт: $(stat -c %s "$f")  строк: $(wc -l < "$f")  mtime: $(stat -c %y "$f" | cut -c1-19)"
    echo "строк чанка (prompt processing, n_tokens =): $(grep -c 'prompt processing, n_tokens =' "$f")"
    echo "итог движка (prompt eval time / eval time):"
    grep -E "prompt eval time|        eval time" "$f" | sed 's/^/    /'
  } >> "$OUT" 2>&1
done

for w in 64k 80k 96k 128k 160k; do
  f="E:/tmp/llama-heretic-q4km-$w-p1.log"
  {
    echo "=== decay $w"
    "$PY" -X utf8 "$DECAY" "$f" 2>&1
    echo "rc=$?"
  } >> "$OUT" 2>&1
done

echo "готово: $OUT"
wc -lc "$OUT"
