#!/bin/bash
# Прогон мерки паритета чисел и ссылок пары stock-vs-fork (EN-база против RU-зеркала).
# Пишет полный вывод в артефакт сеанса, печатает в конец только вердикты и код возврата.
set -u

PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
MEASURE="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/pair_number_parity_2026_11_08.py"
BASE="E:/eXample/Documents/Source/Github/Strata-3060Ti/docs/reports/2026-11-08-stock-vs-fork.md"
MIRROR="E:/eXample/Documents/Source/Github/Strata-3060Ti/docs/reports/2026-11-08-stock-vs-fork.ru.md"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session/pair-parity-ru-vs-en-2026-11-08.txt"

export PYTHONUTF8=1
{
  echo "===== контроль мерки: --selftest ====="
  "$PY" -X utf8 "$MEASURE" --selftest
  echo "rc_selftest=$?"
  echo
  echo "===== числа: база EN против зеркала RU ====="
  "$PY" -X utf8 "$MEASURE" "$BASE" "$MIRROR" --verbose
  echo "rc_numbers=$?"
  echo
  echo "===== ссылки (код-спены): база EN против зеркала RU ====="
  "$PY" -X utf8 "$MEASURE" --links "$BASE" "$MIRROR"
  echo "rc_links=$?"
} > "$OUT" 2>&1

tail -n 60 "$OUT"
wc -l < "$OUT"
