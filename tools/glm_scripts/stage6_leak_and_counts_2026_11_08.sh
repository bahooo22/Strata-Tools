#!/bin/bash
# Мерка перед правкой manifest.js: фактические строки/байты profiles.md +
# leakcheck по всем текстурам, изменённым сегодня (docs RU/EN, harness, черновик публикации).
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1

P="C:/Projects/Strata-3060Ti/harness/reports/profiles.md"
python - <<'PY'
import os
p = r"C:/Projects/Strata-3060Ti/harness/reports/profiles.md"
b = open(p, "rb").read()
print("profiles.md lines=%d bytes=%d" % (b.count(b"\n") + (0 if b.endswith(b"\n") else 1), len(b)))
PY

echo
echo "===== leakcheck: изменённые сегодня тексты ====="
python -X utf8 "E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py" --prose \
  "C:/Projects/Strata-3060Ti/docs/measurements/grid-2026-11-07.md" \
  "C:/Projects/Strata-3060Ti/docs/measurements/grid-2026-11-07.en.md" \
  "C:/Projects/Strata-3060Ti/docs/measurements/grid-2026-11-08.md" \
  "C:/Projects/Strata-3060Ti/docs/measurements/grid-2026-11-08.en.md" \
  "C:/Projects/Strata-3060Ti/docs/reports/2026-11-08-stock-vs-fork.md" \
  "C:/Projects/Strata-3060Ti/docs/reports/2026-11-08-stock-vs-fork.ru.md" \
  "C:/Projects/Strata-3060Ti/harness/reports/profiles.md" \
  "E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session/publish-draft-strata-comment.md"
rc=$?
echo "leakcheck rc=$rc"
