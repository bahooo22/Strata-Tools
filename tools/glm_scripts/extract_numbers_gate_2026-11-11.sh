#!/bin/bash
# Мерка 2.7 (подшаг j): приёмка extract_numbers.py - самотест, корпус, якоря, sabotage на --verify.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
S='/e/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/extract_numbers.py'
SESS='/e/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session'
DOCS='C:\\Projects\\Strata-3060Ti\\docs'

echo '=== 1. компиляция ==='
python -m py_compile "$S"
rc_comp=$?
echo "rc(comp)=$rc_comp"

echo
echo '=== 2. --selftest (саботаж-контроль парсеров) ==='
python "$S" --selftest
rc_st=$?
echo "rc(selftest)=$rc_st"

echo
echo '=== 3. корпус docs: сводка + пофайловая выжимка ==='
python "$S" --docs "$DOCS" --print-md > "$SESS/numbers-corpus-2026-11-11.txt" 2>&1
rc_corpus=$?
echo "rc(corpus)=$rc_corpus"
tail -n 12 "$SESS/numbers-corpus-2026-11-11.txt"

echo
echo '=== 4. --json и --charts ==='
python "$S" --docs "$DOCS" --json "$SESS/numbers-2026-11-11.json" --charts "$SESS/numbers-charts-2026-11-11.json"
rc_out=$?
echo "rc(out)=$rc_out"
ls -la "$SESS/numbers-2026-11-11.json" "$SESS/numbers-charts-2026-11-11.json"

echo
echo '=== 5. --verify на снятом JSON (якоря обязаны быть живыми) ==='
python "$S" --verify "$SESS/numbers-2026-11-11.json"
rc_ver=$?
echo "rc(verify)=$rc_ver"

echo
echo '=== 6. sabotage: подменённое значение обязано покраснеть ==='
python - "$SESS/numbers-2026-11-11.json" "$SESS/numbers-tampered-2026-11-11.json" <<'PY'
import json, sys
obj = json.load(open(sys.argv[1], encoding="utf-8"))
recs = obj["records"]
recs[0]["value"] = recs[0]["value"] + 1.0
recs[1]["ctx"] = recs[1]["ctx"].rsplit(":", 1)[0] + ":1"
json.dump({"records": recs}, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("подменено: records[0].value, records[1].ctx")
PY
python "$S" --verify "$SESS/numbers-tampered-2026-11-11.json"
rc_sab=$?
echo "rc(verify sabotage)=$rc_sab (ожидаем 1)"

echo
echo '=== 7. control: пустой JSON обязан быть провалом меры, а не нулём ==='
echo '{"records": []}' > "$SESS/numbers-empty-2026-11-11.json"
python "$S" --verify "$SESS/numbers-empty-2026-11-11.json"
rc_empty=$?
echo "rc(verify empty)=$rc_empty (ожидаем 1)"

echo
echo '=== 8. --selftest make_compare_charts.py на только что снятом JSON ==='
python '/e/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/make_compare_charts.py' --selftest
rc_charts=$?
echo "rc(charts selftest)=$rc_charts"

echo
echo "ИТОГ: comp=$rc_comp selftest=$rc_st corpus=$rc_corpus out=$rc_out verify=$rc_ver sab=$rc_sab empty=$rc_empty charts=$rc_charts"
