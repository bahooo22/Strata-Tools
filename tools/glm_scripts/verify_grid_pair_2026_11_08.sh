#!/bin/bash
# Приёмка пары grid-2026-11-08: остатки ложных чисел, размеры для manifest, --check.
DOC="C:/Projects/Strata-3060Ti/docs"
G="$DOC/measurements"

echo "== остатки ложных чисел (703.8 / 663.0 / '128k (логи 07.11)') =="
grep -n "703\.8\|663\.0" "$G"/grid-2026-11-08.md "$G"/grid-2026-11-08.en.md
echo "grep rc=$? (1 = чисто)"

echo
echo "== новые якоря в обоих файлах =="
for f in grid-2026-11-08.md grid-2026-11-08.en.md; do
  printf '%-28s 2.1=%s  K=%s  714.0=%s  59.2=%s\n' "$f" \
    "$(grep -c '^### 2\.1' "$G/$f")" \
    "$(grep -c '| K |' "$G/$f")" \
    "$(grep -c '714\.0' "$G/$f")" \
    "$(grep -c '59\.2' "$G/$f")"
done

echo
echo "== размеры (для ручных полей manifest.js) =="
for f in grid-2026-11-08.md grid-2026-11-08.en.md; do
  printf '%-28s lines=%s bytes=%s\n' "$f" "$(wc -l < "$G/$f")" "$(wc -c < "$G/$f")"
done

echo
echo "== что manifest.js говорит про эти две записи =="
grep -n -A6 "grid-2026-11-08" "$DOC/manifest.js" | head -60

echo
echo "== build_manifest.py --check =="
"C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe" -X utf8 "$DOC/build_manifest.py" --check
echo "check rc=$?"
