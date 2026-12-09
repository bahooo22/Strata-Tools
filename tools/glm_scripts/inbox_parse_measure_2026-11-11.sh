#!/usr/bin/env bash
# Мера подшага (b) плана: саботаж-контроли parse_inbox.py + полнота разбора эталонного JSONL-лога.
# Лог сессии живой — размер снимается до прохода, parse_inbox.py обязан отчитаться по снимку.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
DOCS=/c/Projects/Strata-3060Ti/docs
SESS='/e/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session'
LOG='/c/Users/eXample/.qoder/projects/E--eXample-Documents-Source-Github-Fork-gpu-unlock/211f8688-a11f-4b8f-ba1c-23d9f6b9a227.jsonl'

echo '=== 1. саботаж-контроли (ждём 10/10 зелёных, rc=0) ==='
python "$DOCS/parse_inbox.py" --selftest
rc_selftest=$?
echo "rc(selftest)=$rc_selftest"

echo
echo '=== 2. размер эталонного лога до прохода ==='
size_before=$(stat -c %s "$LOG")
echo "bytes_before=$size_before"

echo
echo '=== 3. --fullness --stats на эталонном логе ==='
start=$(date +%s%N)
python "$DOCS/parse_inbox.py" "$LOG" --fullness --stats --json "$SESS/inbox-index-reference.json"
rc_parse=$?
end=$(date +%s%N)
echo "rc(parse)=$rc_parse  мс=$(( (end - start) / 1000000 ))"

echo
echo '=== 4. размер лога после прохода (дописывался ли во время) ==='
size_after=$(stat -c %s "$LOG")
echo "bytes_after=$size_after  доросло=$((size_after - size_before))"

echo
echo '=== 5. сайдеккар: размер и число записей ==='
python - "$SESS/inbox-index-reference.json" <<'PY'
import json, sys, os
p = sys.argv[1]
d = json.load(open(p, encoding="utf-8"))
kb = os.path.getsize(p)
print("записей %d, байт %d (%.1f КиБ), в среднем %.0f Б на запись"
      % (len(d), kb, kb / 1024.0, kb / max(1, len(d))))
print("со значениями outcome: %d, с числами: %d, ru: %d, en: %d, n/a: %d"
      % (sum(1 for e in d if e["outcome"]), sum(1 for e in d if e["has_numbers"]),
         sum(1 for e in d if e["lang"] == "ru"), sum(1 for e in d if e["lang"] == "en"),
         sum(1 for e in d if e["lang"] == "n/a")))
print("дат: %d, сессий: %d" % (len({e["date"] for e in d}), len({e["session"] for e in d})))
PY
echo "rc(summary)=$?"

echo
echo "ИТОГ: selftest rc=$rc_selftest parse rc=$rc_parse"
