#!/bin/bash
# Что за очередь крутится и почему упали E и G: печатаю сами скрипты-запускатели (только чтение).
set -u
H=/c/Projects/Strata-3060Ti/harness/scripts
echo "===== список свежих скриптов очереди в harness/scripts"
ls -l --time-style=+%d.%m.%H:%M "$H" | grep -Ei 'queue|stock|fork|needle' | tail -n 25

echo
echo "===== run-stock-llama-gpu.bat (этап E — упал: '24' is not recognized)"
if [ -f "$H/run-stock-llama-gpu.bat" ]; then
  cat -n "$H/run-stock-llama-gpu.bat"
else
  echo "нет файла"
fi

echo
echo "===== первые 60 строк run-fork-llama-stockflags.bat (этап D — жив сейчас)"
head -n 60 "$H/run-fork-llama-stockflags.bat" 2>&1 | cat -n
