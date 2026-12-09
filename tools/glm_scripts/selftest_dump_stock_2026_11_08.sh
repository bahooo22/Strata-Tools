#!/bin/bash
# Двойной контроль меры dump_stock_rows: настоящий первичник обязан дать rc=0,
# не-JSONL вход — rc=1 с внятной причиной (иначе мера не различает состояния).
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
M="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/dump_stock_rows_2026_11_08.py"
SES="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session"

"$PY" -X utf8 "$M" "$SES"/stock-llama-98304-stock-gpu.jsonl > "$SES/dump-selftest-good.txt" 2>&1
rc_good=$?
"$PY" -X utf8 "$M" "$SES/stock-llama-98304.log" > "$SES/dump-selftest-bad.txt" 2>&1
rc_bad=$?
"$PY" -X utf8 "$M" "$SES/no-such-file.jsonl" > "$SES/dump-selftest-missing.txt" 2>&1
rc_missing=$?

echo "rc_good=$rc_good (ожидаем 0)"
echo "rc_bad=$rc_bad (ожидаем 1)"
echo "rc_missing=$rc_missing (ожидаем 1)"
echo "--- вывод на битом входе ---"
tail -n 2 "$SES/dump-selftest-bad.txt"
echo "--- вывод на отсутствующем файле ---"
tail -n 1 "$SES/dump-selftest-missing.txt"
[ "$rc_good" = "0" ] && [ "$rc_bad" = "1" ] && [ "$rc_missing" = "1" ] && echo "SELFTEST=OK" || echo "SELFTEST=FAIL"
