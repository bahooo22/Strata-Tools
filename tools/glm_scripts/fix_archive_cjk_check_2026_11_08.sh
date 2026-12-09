#!/bin/bash
# Самопроверка правки архива (смешанное слово + живые иероглифы) и пересборка витрины.
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
LEAK="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
SRC="C:/Projects/Strata-3060Ti/docs/archive/2026-10-07_session/agents/agent-report-Оценить-реализуемость-win7x86-1f2865cf.md"
DOCS="C:/Projects/Strata-3060Ti/docs"

echo "== размер и строки исходника после правки"
wc -l -c "$SRC"

echo "== остались ли в исходнике иероглифы или планa"
out=$(grep -c $'[\u3000-\u9fff]' "$SRC"); echo "строк с CJK: $out"
grep -c "планa" "$SRC"; echo "rc=$? (1 = совпадений нет)"

echo "== пересборка витрины"
"$PY" -X utf8 "$DOCS/build_manifest.py"; echo "rc=$?"

echo "== build_manifest --check"
"$PY" -X utf8 "$DOCS/build_manifest.py" --check; echo "rc=$?"

echo "== запись манифеста для этого архивного файла (bytes/lines/headings)"
grep -n "agent-report-Оценить-реализуемость-win7x86-1f2865cf" "$DOCS/manifest.js" | cut -c1-320

echo "== leakcheck манифеста и витрины: только строки-findings"
for f in "$DOCS/manifest.js" "$DOCS/data.js"; do
  out=$("$PY" -X utf8 "$LEAK" "$f" 2>&1); rc=$?
  echo "leak rc=$rc $(basename "$f")"
  echo "$out" | grep -E "^(C:|.*):[0-9]+: " | cut -c1-140
done
