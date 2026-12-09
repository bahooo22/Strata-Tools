#!/bin/bash
# Точечная приёмка этапа 6: leakcheck самой пары отчётов + дословная съёмка строк, на которые
# отчёт ссылается в glm/2026-11-08_session/second-grid-sources.md (мерка якорей glm/ не видит:
# её ROOTS не включают этот каталог, поэтому «нет файла» там — ложная поломка).
set -u
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
LEAK="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
DOCS="C:/Projects/Strata-3060Ti/docs"
SRC="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session/second-grid-sources.md"

for f in "$DOCS/reports/2026-11-08-stock-vs-fork.md" "$DOCS/reports/2026-11-08-stock-vs-fork.ru.md"; do
  echo "=== leak $f"
  "$PY" -X utf8 "$LEAK" "$f"
  echo "rc=$?"
done

echo "=== second-grid-sources.md: число строк и cited-строки"
"$PY" -X utf8 - <<'PYEOF'
import pathlib
p = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session/second-grid-sources.md")
lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
print("lines_total=%d" % len(lines))
for n in (22, 59, 60, 91, 111, 313, 337):
    if n <= len(lines):
        print("%3d: %s" % (n, lines[n - 1][:150]))
    else:
        print("%3d: НЕТ СТРОКИ (файл короче)" % n)
PYEOF
echo "rc=$?"
