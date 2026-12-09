#!/bin/bash
# Компактный повторный гейт документов после правки индексов и manifest.js (08.11).
# Печатает только итоги: leakcheck по девяти файлам, пересборка витрины, --check, якоря без подробностей.
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
LEAK="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
DOCS="C:/Projects/Strata-3060Ti/docs"
ANCH="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/check_md_anchors.py"

for f in \
  "$DOCS/reports/2026-11-08-stock-vs-fork.md" \
  "$DOCS/reports/2026-11-08-stock-vs-fork.ru.md" \
  "$DOCS/README.md" \
  "$DOCS/README.en.md" \
  "$DOCS/measurements/grid-2026-11-08.md" \
  "$DOCS/measurements/grid-2026-11-08.en.md" \
  "$DOCS/measurements/README.md" \
  "$DOCS/measurements/README.en.md" \
  "$DOCS/manifest.js" ; do
  out=$("$PY" -X utf8 "$LEAK" "$f" 2>&1); rc=$?
  echo "leak rc=$rc  $(basename "$f")  |  $(echo "$out" | tr '\n' ' ' | cut -c1-110)"
done

echo "== якоря: только итоговая строка мерки"
for f in "$DOCS/reports/2026-11-08-stock-vs-fork.md" "$DOCS/reports/2026-11-08-stock-vs-fork.ru.md"; do
  out=$("$PY" -X utf8 "$ANCH" "$f" --only-bad 2>&1); rc=$?
  echo "anchors rc=$rc  $(basename "$f")  |  $(echo "$out" | grep -E 'якорей' | tail -1)"
done

echo "== пересборка витрины"
out=$("$PY" -X utf8 "$DOCS/build_manifest.py" 2>&1); rc=$?
echo "rebuild rc=$rc"; echo "$out" | cut -c1-160

echo "== build_manifest --check"
out=$("$PY" -X utf8 "$DOCS/build_manifest.py" --check 2>&1); rc=$?
echo "check rc=$rc"; echo "$out" | cut -c1-160

echo "== числа ручной записи manifest.js против диска"
"$PY" -X utf8 - "$DOCS" <<'PYEOF'
import os, re, sys
docs = sys.argv[1]
src = open(os.path.join(docs, "manifest.js"), encoding="utf-8").read()
bad = 0
for m in re.finditer(r'path: "([^"]+)"[^\n]*?lines: (\d+), bytes: (\d+)', src):
    rel, lines, byts = m.group(1), int(m.group(2)), int(m.group(3))
    p = os.path.join(docs, rel)
    if not os.path.isfile(p):
        continue
    raw = open(p, "rb").read()
    b = len(raw)
    l = raw.count(b"\n") + (0 if raw.endswith(b"\n") else 1)
    if (b, l) != (byts, lines):
        bad += 1
        print("РАЗОШЛОСЬ: %s manifest %d/%d, диск %d/%d (байт/строк)" % (rel, byts, lines, b, l))
print("проверено ручных записей, расхождений: %d" % bad)
PYEOF
echo "rc=$?"
