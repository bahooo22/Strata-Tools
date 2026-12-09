#!/bin/bash
# Подшаг (h): сайдеккар с предпросмотром раскладки (dest, adopted_path) + гейты витрины.
# Пишет inbox_autopilot.py --parse (не parse_inbox.py --js): предпросмотр имени живёт в автомике,
# и проверять надо тот файл, который читает витрина.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
DOCS=/c/Projects/Strata-3060Ti/docs
SESS='/e/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session'

echo '=== 1. --parse: сегменты, сайдеккар с dest ==='
start=$(date +%s%N)
python "$DOCS/inbox_autopilot.py" --parse
rc_parse=$?
end=$(date +%s%N)
echo "rc(parse)=$rc_parse  мс=$(( (end - start) / 1000000 ))"
cp "$DOCS/inbox-index.js" "$SESS/inbox-index-h1.js"

echo
echo '=== 2. детерминизм: второй прогон побайтово ==='
python "$DOCS/inbox_autopilot.py" --parse > /dev/null 2>&1
echo "rc(progon2)=$?"
if cmp -s "$SESS/inbox-index-h1.js" "$DOCS/inbox-index.js"; then
  echo "ДЕТЕРМИНИЗМ OK"; rc_det=0
else
  echo "ДЕТЕРМИНИЗМ FAIL"; rc_det=1
fi
ls -la "$DOCS/inbox-index.js"

echo
echo '=== 3. поля предпросмотра: сколько записей с dest и с adopted_path ==='
python - "$DOCS/inbox-index.js" <<'PY'
import json, sys, collections
src = open(sys.argv[1], encoding="utf-8").read()
body = src[src.index("[") : src.rindex("]") + 1]
rows = json.loads(body)
with_dest = [r for r in rows if r.get("dest")]
linked = [r for r in rows if r.get("adopted_path")]
secs = collections.Counter(r.get("section") or "-" for r in rows)
print("записей %d, с предпросмотром раскладки %d, со ссылкой на записанный %d"
      % (len(rows), len(with_dest), len(linked)))
print("разделы:", ", ".join("%s %d" % kv for kv in sorted(secs.items())))
low = [r for r in rows if r.get("section") == "imported" and (r.get("confidence") or 0) < 0.6]
print("ждут проверки (imported и confidence < 0.6): %d" % len(low))
print("пример dest:", json.dumps((with_dest[0]["dest"] if with_dest else []), ensure_ascii=False))
print("размер строки сайдечка, байт на запись: %.0f" % (len(src) / max(1, len(rows))))
PY
echo "rc(fields)=$?"

echo
echo '=== 4. гейты витрины ==='
python "$DOCS/build_manifest.py" --check
rc_check=$?
echo "rc(check)=$rc_check"
python "$DOCS/build_manifest.py" --check-budget
rc_budget=$?
echo "rc(check-budget)=$rc_budget"

echo
echo "ИТОГ: parse=$rc_parse det=$rc_det check=$rc_check budget=$rc_budget"
