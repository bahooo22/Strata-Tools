#!/bin/bash
# Гейты после правки §4 (ответ по классам задач) в grid-2026-11-08.md/.en.md и manifest.js:
# пересборка витрины, --check, фактические счётчики, leakcheck по трём изменённым текстам.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session/stage3-class-gates.txt"

{
  echo "===== build_manifest.py (сборка) ====="
  python C:/Projects/Strata-3060Ti/docs/build_manifest.py > /dev/null; echo "build rc=$?"
  echo
  echo "===== build_manifest.py --check (ищем замечания) ====="
  python C:/Projects/Strata-3060Ti/docs/build_manifest.py --check > "$OUT.check" 2>&1
  echo "check rc=$?"
  grep -c 'замечание' "$OUT.check" || true
  grep -n 'grid-2026-11-08' "$OUT.check" | head -8
  echo
  echo "===== фактические счётчики ====="
  python - <<'PY'
for p in (r"C:/Projects/Strata-3060Ti/docs/measurements/grid-2026-11-08.md",
          r"C:/Projects/Strata-3060Ti/docs/measurements/grid-2026-11-08.en.md",
          r"C:/Projects/Strata-3060Ti/docs/manifest.js"):
    b = open(p, "rb").read()
    print("%s lines=%d bytes=%d" % (p.rsplit("/", 1)[-1],
                                    b.count(b"\n") + (0 if b.endswith(b"\n") else 1), len(b)))
PY
} > "$OUT" 2>&1
cat "$OUT"

echo
echo "===== leakcheck: три изменённых текста ====="
python -X utf8 "E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py" --prose \
  "C:/Projects/Strata-3060Ti/docs/measurements/grid-2026-11-08.md" \
  "C:/Projects/Strata-3060Ti/docs/measurements/grid-2026-11-08.en.md" \
  "C:/Projects/Strata-3060Ti/docs/manifest.js"
echo "leakcheck rc=$?"
